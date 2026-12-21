"""Check actual pilot result files and their independent PX4/Gazebo measurements."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path

from audit_outputs import audit, read_manifest

ROOT = Path(__file__).resolve().parent


def validate(expected, design, results, work, version, group):
    report = audit(expected, design, results, version)
    runs = [row for row in report['runs'] if row['group_key'] == group]
    if len(runs) != 4 or report['issues'] or any(row['status'] != 'valid_result' for row in runs):
        raise ValueError(f"Pilot audit incomplete: {[(r['run_id'], r['status']) for r in runs]}; issues={report['issue_counts']}")
    summary = []
    for run in runs:
        record = json.loads((results / run['valid_file']).read_text())
        observations = record['observations']
        measurement_file = (work / record['measurement_file']).resolve()
        if not measurement_file.is_relative_to(work.resolve()):
            raise ValueError('Measurement path outside experiment work directory')
        with measurement_file.open(newline='') as handle:
            samples = list(csv.DictReader(handle))
        serials = {'UAV-001', 'UAV-002', 'UAV-003'}
        sample_counts = Counter(row['vehicle'] for row in samples)
        initial = {row['vehicle']: row for row in observations if row['event'] == 'initial'}
        if set(sample_counts) != serials or set(initial) != serials or min(sample_counts.values()) < 10:
            raise ValueError(f"Missing live samples: {run['run_id']}")
        decisions = [row for row in observations if row['event'] == 'energy_evaluation']
        if set(row['vehicle'] for row in decisions) != serials:
            raise ValueError(f"Missing energy decisions: {run['run_id']}")
        method = expected[run['run_id']]['energy_method']
        if any(row['method'] != method for row in decisions):
            raise ValueError('Incorrect active energy method')
        for decision in decisions:
            threshold = decision['threshold_pct']
            if method == 'fixed_20' and threshold != 20:
                raise ValueError('Incorrect fixed threshold')
            if method == 'route_uncertainty' and (threshold is None or not math.isclose(
                    threshold, decision['return_cost_pp'] + decision['margin_pp'])):
                raise ValueError('Incorrect route uncertainty threshold')
            if (decision['decision'] == 'leave') != (decision['battery_pct'] < threshold):
                raise ValueError('Inconsistent energy decision')
        handoffs = [row for row in observations if row['event'] == 'handoff']
        if expected[run['run_id']]['handoff_enabled'] == 'False' and handoffs:
            raise ValueError('Handoffs observed with handoff disabled')
        for event in record['events']:
            if event['type'] == 'connection_loss' and event['status'] == 'applied':
                if not any(row['vehicle'] == 'UAV-002' and row['connected'] == 'False' for row in samples):
                    raise ValueError('No measured coordinator-link outage')
            if event['type'] == 'connection_restore' and event['status'] == 'applied':
                if not any(row['vehicle'] == 'UAV-002' and row['connected'] == 'True' and
                           float(row['elapsed_sim_s']) >= event['scheduled_s'] for row in samples):
                    # A vehicle that already landed does not generate further active flight samples.
                    if record['result']['vehicles'][1]['landed_at'] is None:
                        raise ValueError('No measured recovery after outage')
        for sample in samples:
            if not all(math.isfinite(float(sample[key])) for key in ('elapsed_sim_s','north_m','east_m','down_m',
                        'truth_north_m','truth_east_m','truth_down_m','model_battery_pct','px4_battery_pct')):
                raise ValueError('Missing or nonfinite live measurement')
        result = record['result']
        summary.append({'run_id':run['run_id'],'version':version,'outcome':result['outcome'],
                        'cells_visited':result['cells_visited'],'elapsed_sim_s':round(result['elapsed_sim_s'],3),
                        'measurement_rows':len(samples),'energy_decisions':len(decisions),'handoffs':len(handoffs),
                        'event_states':{e['type']:e['status'] for e in record['events']}})
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results-dir',type=Path,required=True)
    parser.add_argument('--work-dir',type=Path,required=True)
    parser.add_argument('--version',required=True)
    parser.add_argument('--group',default='open-easy-101')
    args=parser.parse_args()
    summary=validate(read_manifest(ROOT/'run-matrix.csv'),json.loads((ROOT/'design.json').read_text()),
                     args.results_dir,args.work_dir,args.version,args.group)
    print(json.dumps(summary,indent=2))
    print('PASS: 4/4 actual pilot runs and independent measurement records')


if __name__=='__main__':
    main()
