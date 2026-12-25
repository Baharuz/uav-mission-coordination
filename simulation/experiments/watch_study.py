"""Supervise one local SITL study. Stop on audit issues or persistent technical faults."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from audit_outputs import audit, read_manifest
from run_study import ROOT, recover_interrupted


def busy(work):
    with (work / 'lock').open('a') as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def save_progress(folder, report):
    path = folder / 'progress.json'
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n')
    os.replace(temporary, path)
    print(time.strftime('%FT%TZ', time.gmtime()), report['status_counts'],
          report['valid_outcomes'], report['issue_counts'], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path, required=True)
    parser.add_argument('--pilot', type=Path, required=True)
    parser.add_argument('--px4-package', type=Path, required=True)
    parser.add_argument('--version', required=True)
    args = parser.parse_args()
    study, pilot = args.study.resolve(), args.pilot.resolve()
    work, results = study / 'work', study / 'results'
    expected = read_manifest(ROOT / 'run-matrix.csv')
    design = json.loads((ROOT / 'design.json').read_text())
    if not results.is_dir() or not work.is_dir() or study == pilot:
        parser.error('Use the existing main-study directory, separate from the pilot data.')
    with (study / 'supervisor.lock').open('a') as supervisor:
        fcntl.flock(supervisor.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = None
        while True:
            if busy(work):
                # The live runner owns the lock, including between two flights.
                count = len(list(results.glob('*.json')))
                if count != previous:
                    report = audit(expected, design, results, args.version)
                    save_progress(study, report)
                    previous = count
                time.sleep(15)
                continue
            recover_interrupted(expected, design, args.version, results, work)
            report = audit(expected, design, results, args.version)
            save_progress(study, report)
            if report['issues']:
                raise RuntimeError('Manual inspection required: invalid attempt chain or result')
            if report['status_counts'].get('valid_result', 0) == len(expected):
                output = study / 'final'
                if not output.exists():
                    subprocess.run([sys.executable, str(ROOT/'export_study.py'), '--results-dir',
                                    str(results), '--work-dir', str(work), '--output', str(output),
                                    '--version', args.version], check=True)
                print('DONE: 240/240. Final evidence:', output, flush=True)
                return 0
            for row in report['runs']:
                if row['status'] == 'retry_required' and row['attempt_files'] >= 3:
                    raise RuntimeError(f"Review repeated technical interruptions: {row['run_id']}")
            command = [sys.executable, '-u', str(ROOT/'run_study.py'),
                       '--px4-package', str(args.px4_package.resolve()),
                       '--pilot-results', str(pilot/'results'), '--pilot-work', str(pilot/'work'),
                       '--results-dir', str(results), '--work-dir', str(work),
                       '--version', args.version, '--report', str(study/'audit.json')]
            with (study/'study.log').open('a') as log:
                code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
            if code and len(list(results.glob('*.json'))) <= report['attempt_files']:
                raise RuntimeError(f'Study stopped before publishing any further attempts (exit {code})')
            time.sleep(5)


if __name__ == '__main__':
    raise SystemExit(main())
