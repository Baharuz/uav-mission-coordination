"""Create synthetic attempts and verify that the audit handles invalid outputs."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from audit_outputs import audit, effective_settings, read_manifest

ROOT = Path(__file__).resolve().parent
VERSION = 'a' * 40


def attempt(row, number=1, outcome='success'):
    elapsed = 40 if outcome == 'technical_interruption' else 200
    events = []
    for plan in json.loads(row['external_events_json']):
        reached = plan['at_s'] <= elapsed
        events.append({
            'type': plan['type'], 'vehicle': plan.get('vehicle'),
            'scheduled_s': plan['at_s'], 'status': 'applied' if reached else 'not_reached',
            'observed_at_s': plan['at_s'] if reached else None,
        })
    result = {'outcome': outcome, 'elapsed_sim_s': elapsed,
              'data_complete': outcome != 'technical_interruption',
              'reason': {'success': 'Coverage completed', 'mission_failure': 'Coverage target missed',
                         'technical_interruption': 'Synthetic simulator process crash'}[outcome]}
    if result['data_complete']:
        result.update(cells_total=16, cells_visited=16 if outcome == 'success' else 12,
                      deadline_met=outcome == 'success', vehicles=[
                          {'serial': vehicle['serial'], 'classification': 'common_return',
                           'landed_at': '2026-12-20T12:03:10+00:00', 'remaining_battery_pct': 34}
                          for vehicle in json.loads(row['initial_state_json'])])
    return {'schema_version': 1, 'design_version': 1, 'run_id': row['run_key'],
            'attempt_no': number, 'version': VERSION, 'settings': effective_settings(row),
            'started_at': '2026-12-20T12:00:00+00:00',
            'finished_at': '2026-12-20T12:04:00+00:00', 'events': events, 'result': result}


def write(directory, record, subdir='', suffix='.json'):
    path = directory / subdir / f"{record['run_id']}--attempt-{record['attempt_no']}{suffix}"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as handle:
        json.dump(record, handle, indent=2)
    return path


def verify(directory):
    expected = read_manifest(ROOT / 'run-matrix.csv')
    design = json.loads((ROOT / 'design.json').read_text())
    rows = list(expected.values())
    write(directory, attempt(rows[0]))
    write(directory, attempt(rows[1], outcome='mission_failure'))
    first = write(directory, attempt(rows[2], outcome='technical_interruption'))
    original = hashlib.sha256(first.read_bytes()).hexdigest()
    write(directory, attempt(rows[2], 2))
    write(directory, attempt(rows[3]))
    write(directory, attempt(rows[3]), 'duplicate')
    truncated = directory / f"{rows[4]['run_key']}--attempt-1.json"
    with truncated.open('x') as handle:
        handle.write('{"run_id":')
    # Row 5 is intentionally missing.
    write(directory, attempt(rows[6], outcome='technical_interruption'))
    bad = attempt(rows[7])
    bad['version'] = 'b' * 40
    bad['settings']['energy_method'] = 'wrong'
    bad['events'].pop()
    write(directory, bad)
    write(directory, attempt(rows[8], 2))
    write(directory, attempt(rows[9], outcome='mission_failure'))
    write(directory, attempt(rows[9], 2))
    write(directory, attempt(rows[10]), suffix='.json.partial')
    report = audit(expected, design, directory, VERSION)
    assert report['status_counts'] == {'valid_result': 4, 'invalid_or_incomplete': 5,
                                        'missing': 230, 'retry_required': 1}, report['status_counts']
    assert report['valid_outcomes'] == {'success': 2, 'mission_failure': 2}
    counts = report['issue_counts']
    for code, count in {'duplicate_attempt': 2, 'partial_or_invalid_json': 1,
                        'settings_mismatch': 1, 'software_version_mismatch': 1,
                        'event_count_mismatch': 1, 'attempt_sequence_gap': 1,
                        'retry_after_valid_result': 1, 'partial_file_not_finalized': 1}.items():
        assert counts.get(code) == count, (code, counts)
    assert report['runs'][2]['technical_attempts'] == '1'
    assert report['runs'][2]['valid_attempt_no'] == 2
    assert report['runs'][9]['valid_attempt_no'] == 1
    assert hashlib.sha256(first.read_bytes()).hexdigest() == original
    print('PASS: synthetic records, duplicate/partial/missing files, version/settings/events, retry sequence')
    print('PASS: first technical attempt preserved byte-for-byte; valid mission failures retained')
    print(json.dumps({key: report[key] for key in ('expected_runs', 'attempt_files', 'status_counts',
                                                   'valid_outcomes', 'issue_counts')}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture-dir', type=Path)
    args = parser.parse_args()
    if args.fixture_dir:
        args.fixture_dir.mkdir(parents=True, exist_ok=True)
        verify(args.fixture_dir)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            verify(Path(tmp))
