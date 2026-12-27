"""Gate the full 240-run study on four live pilot results and preserve interrupted attempts."""
import argparse
import csv
from datetime import datetime, timezone
import fcntl
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from audit_outputs import audit, effective_settings, read_manifest
from verify_live_pilots import validate

ROOT = Path(__file__).resolve().parent
ATTEMPT_DIRECTORY = re.compile(r'(.+)--?attempt-(\d+)-[^/]+$')


def recover_interrupted(expected, design, version, results, work):
    """Recover metadata only when an abandoned attempt has no final record."""
    results.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    with (work / 'lock').open('a') as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        abandoned = {}
        for directory in sorted(work.iterdir()):
            match = ATTEMPT_DIRECTORY.fullmatch(directory.name)
            if not directory.is_dir() or not match:
                continue
            run_id, attempt = match[1], int(match[2])
            if run_id not in expected:
                raise ValueError(f'Unknown experiment directory {directory.name}')
            destination = results / f'{run_id}--attempt-{attempt}.json'
            if destination.exists():
                continue
            if destination in abandoned:
                raise ValueError(f'Multiple unfinalized attempts for {run_id}/{attempt}')
            abandoned[destination] = directory
        for destination, directory in abandoned.items():
            match = ATTEMPT_DIRECTORY.fullmatch(directory.name)
            run_id, attempt = match[1], int(match[2])
            row = expected[run_id]
            path = directory / 'measurements.csv'
            elapsed = 0.0
            if path.exists():
                with path.open(newline='') as handle:
                    for sample in csv.DictReader(handle):
                        try:
                            sample_elapsed = float(sample.get('elapsed_sim_s') or 0)
                            if math.isfinite(sample_elapsed):
                                elapsed = max(elapsed, sample_elapsed)
                        except ValueError:
                            pass
            files = [p for p in directory.iterdir() if p.is_file()]
            times = [p.stat().st_mtime for p in files] or [directory.stat().st_mtime]
            def stamp(value):
                return datetime.fromtimestamp(value, timezone.utc).isoformat()
            reason = 'Execution stopped before atomic result publication; raw evidence retained'
            events = []
            for planned in json.loads(row['external_events_json']):
                reached = planned['at_s'] <= elapsed
                events.append({'type':planned['type'],'vehicle':planned.get('vehicle'),
                               'scheduled_s':planned['at_s'],'observed_at_s':None,
                               'status':'skipped' if reached else 'not_reached',
                               **({'reason':'Event outcome unavailable after interrupted process'} if reached else {})})
            record = {'schema_version':1,'design_version':design['design_version'],'run_id':run_id,
                      'attempt_no':attempt,'version':version,'settings':effective_settings(row),
                      'started_at':stamp(min(times)),'finished_at':stamp(max(times)),
                      'events':events,'result':{'outcome':'technical_interruption','reason':reason,
                      'elapsed_sim_s':elapsed,'data_complete':False},'observations':[],
                      'measurement_file':str(path.relative_to(work)),
                      'recovery_note':'File modification bounds used for recovered start/finish timestamps.'}
            # The same immutable publish operation used by the live runner.
            with tempfile.NamedTemporaryFile(mode='w',dir=results,delete=False) as handle:
                json.dump(record,handle,indent=2)
                handle.write('\n'); handle.flush(); os.fsync(handle.fileno())
                temporary = Path(handle.name)
            try:
                os.link(temporary,destination)
            finally:
                temporary.unlink()
            print(f'RECOVERED technical interruption {run_id} attempt {attempt}',flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('px4-package','results-dir','work-dir','pilot-results','pilot-work','report'):
        parser.add_argument('--'+option,type=Path,required=True)
    parser.add_argument('--version',required=True)
    parser.add_argument('--pilot-group',default='open-easy-101')
    args = parser.parse_args()
    expected = read_manifest(ROOT/'run-matrix.csv')
    design = json.loads((ROOT/'design.json').read_text())
    summary = validate(expected,design,args.pilot_results,args.pilot_work,args.version,args.pilot_group)
    print(json.dumps(summary,indent=2),flush=True)
    recover_interrupted(expected,design,args.version,args.results_dir,args.work_dir)
    report = audit(expected,design,args.results_dir,args.version)
    if report['issues']:
        raise RuntimeError(f"Existing study outputs need review: {report['issue_counts']}")
    subprocess.run([sys.executable,str(ROOT/'verify_world.py'),'--px4-package',str(args.px4_package),
                    '--work-dir',str(args.work_dir/'world-checks')],check=True)
    print(f"START 240-run study: {report['status_counts']}",flush=True)
    command = [sys.executable,str(ROOT/'sitl_runner.py'),'--all','--pilot-group',args.pilot_group,
               '--pilot-results',str(args.pilot_results),'--px4-package',str(args.px4_package),
               '--results-dir',str(args.results_dir),'--work-dir',str(args.work_dir),'--version',args.version]
    try:
        return subprocess.run(command).returncode
    finally:
        subprocess.run([sys.executable,str(ROOT/'audit_outputs.py'),'--results-dir',str(args.results_dir),
                        '--version',args.version,'--report',str(args.report)],check=False)


if __name__ == '__main__':
    raise SystemExit(main())
