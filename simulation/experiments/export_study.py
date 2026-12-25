"""Export audited main-study results and original telemetry by matched group."""
import argparse
import csv
import hashlib
import gzip
import io
import json
import math
from pathlib import Path
import tarfile
import tempfile
from collections import Counter, defaultdict

from audit_outputs import audit, read_manifest

ROOT = Path(__file__).resolve().parent


def write_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def evidence(record, work):
    relative = Path(record['measurement_file'])
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError('Measurement must be inside the study work directory')
    path = (work / relative).resolve()
    if not path.is_relative_to(work.resolve()) or path.name != 'measurements.csv':
        raise ValueError(f"Unexpected measurement path for {record['run_id']}")
    if not path.exists() and record['result']['outcome'] == 'technical_interruption':
        return None, 0
    data = path.read_bytes()
    if record['result']['outcome'] == 'technical_interruption':
        return data, 0
    vehicles = {v['serial']:v for v in record['result']['vehicles']}
    counts = Counter()
    sums = Counter()
    last = {}
    for row in csv.DictReader(io.StringIO(data.decode('utf-8'))):
        serial = row['vehicle']
        elapsed = float(row['elapsed_sim_s'])
        if not math.isfinite(elapsed) or not last.get(serial, -1) < elapsed <= record['result']['elapsed_sim_s']:
            raise ValueError(f"Invalid sample time in {path}")
        last[serial] = elapsed
        err = math.hypot(float(row['north_m']) - float(row['truth_north_m']),
                         float(row['east_m']) - float(row['truth_east_m']))
        if not math.isfinite(err) or not math.isclose(err, float(row['horizontal_error_m']), abs_tol=1e-8):
            raise ValueError(f"Horizontal error mismatch in {path}")
        counts[serial] += 1
        sums[serial] += err * err
    if set(counts) != set(vehicles):
        raise ValueError(f"Missing vehicle in {path}")
    for serial, vehicle in vehicles.items():
        if counts[serial] != vehicle['samples'] or not math.isclose(
                math.sqrt(sums[serial] / counts[serial]), vehicle['rmse_m'], abs_tol=1e-8):
            raise ValueError(f"Telemetry and result disagree in {path}: {serial}")
    return data, sum(counts.values())


def export(results, work, output, version, partial=False):
    expected = read_manifest(ROOT / 'run-matrix.csv')
    design = json.loads((ROOT / 'design.json').read_text())
    report = audit(expected, design, results, version)
    if report['issues']:
        raise ValueError(f"Audit issues: {report['issue_counts']}")
    valid = [run for run in report['runs'] if run['status'] == 'valid_result']
    if not valid or (len(valid) != len(expected) and not partial):
        raise ValueError(f"{len(valid)}/{len(expected)} valid runs. Use --partial for a progress snapshot.")
    output.mkdir(parents=True, exist_ok=True)
    groups = defaultdict(list)
    for attempt in report['attempts']:
        groups[expected[attempt['run_id']]['group_key']].append(attempt)
    outcomes = []
    hashes = []
    for group, attempts in groups.items():
        archive = output / f'{group}.tar.gz'
        # Normalize archive metadata so unchanged matched groups keep the same digest.
        with archive.open('wb') as handle, gzip.GzipFile(filename='',mode='wb',fileobj=handle,mtime=0) as gz:
            with tarfile.open(fileobj=gz,mode='w|') as tar:
                for attempt in attempts:
                    source = results / attempt['file']
                    raw = source.read_bytes()
                    record = json.loads(raw)
                    measurements, count = evidence(record, work)
                    for name, content in [('results/'+attempt['file'], raw),
                                          ('work/'+record['measurement_file'], measurements)]:
                        if content is None:
                            continue
                        info = tarfile.TarInfo(name)
                        info.size = len(content)
                        tar.addfile(info, io.BytesIO(content))
                    result = record['result']
                    if result['outcome'] == 'technical_interruption':
                        continue
                    row = expected[record['run_id']]
                    outcomes.append(dict(run_id=record['run_id'], attempt_no=record['attempt_no'],
                        map=row['map'], difficulty=row['difficulty'], seed=row['seed'],
                        configuration=row['configuration'], outcome=result['outcome'],
                        cells_visited=result['cells_visited'], cells_total=result['cells_total'],
                        elapsed_sim_s=round(result['elapsed_sim_s'],3),
                        landed=sum(v['landed_at'] is not None for v in result['vehicles']),
                        handed_off_cells=result['handed_off_cells'], measurement_rows=count,
                        version=record['version'], result_sha256=hashlib.sha256(raw).hexdigest(),
                        measurements_sha256=hashlib.sha256(measurements).hexdigest()))
        hashes.append(f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n")
    write_csv(output/'outcomes.csv',outcomes)
    write_csv(output/'audit.csv',report['runs'])
    (output/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    (output/'SHA256SUMS').write_text(''.join(hashes))
    counts = Counter(row['run_id'].rsplit('-',1)[0] for row in outcomes)
    summary = dict(complete=len(valid)==len(expected), valid_runs=len(valid), planned_runs=len(expected),
                   complete_groups=sum(n==4 for n in counts.values()), attempts=report['attempt_files'],
                   technical_interruptions=sum(a['outcome']=='technical_interruption' for a in report['attempts']),
                   outcomes=report['valid_outcomes'], measurement_rows=sum(r['measurement_rows'] for r in outcomes),
                   issues=report['issue_counts'],version=version)
    state = 'Tamamlandı' if summary['complete'] else 'Ara sonuç'
    page = [
        f"# Ana deney sonuçları · {state}",
        '',
        f"**{len(valid)}/{len(expected)} geçerli koşu** · {summary['complete_groups']}/60 eşleştirilmiş grup · "
        f"{summary['measurement_rows']:,} ölçüm satırı".replace(',', '.'),
        '',
        f"Denetlenen {summary['attempts']} denemede {summary['outcomes'].get('success',0)} başarı, "
        f"{summary['outcomes'].get('mission_failure',0)} görev başarısızlığı ve "
        f"{summary['technical_interruptions']} teknik kesinti kaydedildi. Pilotlar ayrı tutuldu.",
        '',
        'Her aracın yatay hatası Gazebo referansı ve EKF2 konum kestiriminden yeniden hesaplandı. '
        'Örnek sayıları ve karekök ortalama kare hataları araç sonuçlarıyla karşılaştırıldı.',
        '',
        '[Sonuçlar](outcomes.csv) · [240 koşunun durumu](audit.csv) · [Deneme geçmişi](audit.json) · [Özet](summary.json)',
        '',
        '| Harita | Zorluk | Tohum | Geçerli koşu | Başarı | Görev başarısızlığı | Ham kayıtlar |',
        '|---|---|---:|---:|---:|---:|---|',
    ]
    for group in groups:
        subset = [row for row in outcomes if expected[row['run_id']]['group_key'] == group]
        settings = expected[groups[group][0]['run_id']]
        successes = sum(row['outcome']=='success' for row in subset)
        page.append(f"| {settings['map']} | {settings['difficulty']} | {settings['seed']} | {len(subset)}/4 "
                    f"| {successes} | {len(subset)-successes} | [{group}]({group}.tar.gz) |")
    page += ['', '## Ham veriyi doğrulama', '',
             'Depo kökünden aşağıdaki komutları çalıştırın. Bir teknik kesinti olursa '
             'ilk kayıt saklanır. Yeni deneme aynı koşu kimliğini ve artan deneme numarasını taşır.',
             '', '```bash', 'set -e', 'source_dir=docs/validation/experiment-main',
             'raw=$(mktemp -d)', '(cd "$source_dir" && sha256sum -c SHA256SUMS)',
             'for file in "$source_dir"/*.tar.gz; do tar -xzf "$file" -C "$raw"; done',
             'python3 simulation/experiments/export_study.py --results-dir "$raw/results" '
             '--work-dir "$raw/work" --output "$raw/check" --version ' + version + ('' if summary['complete'] else ' --partial'),
             'diff -u "$source_dir/outcomes.csv" "$raw/check/outcomes.csv"',
             'diff -u "$source_dir/audit.csv" "$raw/check/audit.csv"', '```', '']
    (output/'README.md').write_text('\n'.join(page), encoding='utf-8')
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return summary


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('results-dir','work-dir','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--version',required=True)
    parser.add_argument('--partial',action='store_true',help='Allow a clearly marked incomplete snapshot')
    args=parser.parse_args()
    if args.output.exists():
        parser.error('Provide a fresh output directory to preserve previous snapshots.')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temporary:
        target=Path(temporary)/'snapshot'
        summary=export(args.results_dir,args.work_dir,target,args.version,args.partial)
        target.rename(args.output)
    print(json.dumps(summary,indent=2))
