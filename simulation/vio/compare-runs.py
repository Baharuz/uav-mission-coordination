"""Task 5.1: compare repeated pilot runs that started from the same state.

Each argument is a `rescue-vio-flight-*` directory. The script reports where
each run started and ended, how long it flew, how far it travelled, and (when the
rosbag is present) the VIO error of that run. The cross-run spread is what the
"same start, four runs" acceptance needs.

    python3 simulation/vio/compare-runs.py ~/rescue-vio-flight-A ~/rescue-vio-flight-B [--json out.json]
"""
import argparse
import csv
import importlib.util
from pathlib import Path
import json
import math

import numpy as np

# Same thresholds the campaign uses to call a set of runs repeatable.
START_SPREAD_M = 0.05
DURATION_SPREAD_S = 2.0
PATH_SPREAD_M = 0.5


def load_vio_module():
    path = Path(__file__).with_name("analyze-flight.py")
    spec = importlib.util.spec_from_file_location("analyze_flight", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_summary(flight_dir):
    rows = []
    with (flight_dir / "flight.csv").open() as handle:
        for row in csv.DictReader(handle):
            rows.append((float(row["elapsed_s"]), float(row["truth_n"]),
                         float(row["truth_e"]), float(row["truth_d"])))
    if not rows:
        raise SystemExit(f"{flight_dir}: flight.csv is empty")
    path_length = sum(
        math.dist(rows[index][1:], rows[index + 1][1:]) for index in range(len(rows) - 1)
    )
    return {
        "dir": flight_dir.name,
        "samples": len(rows),
        "start": [round(value, 4) for value in rows[0][1:]],
        "end": [round(value, 4) for value in rows[-1][1:]],
        "durationS": round(rows[-1][0] - rows[0][0], 2),
        "pathM": round(path_length, 2),
        "maxAltitudeM": round(max(-row[3] for row in rows), 2),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dirs", nargs="+", type=Path)
    parser.add_argument("--json")
    args = parser.parse_args()

    summaries = []
    vio = load_vio_module()
    for directory in args.dirs:
        summary = run_summary(directory.expanduser())
        bag = directory.expanduser() / "odometry"
        if (bag / "metadata.yaml").exists():
            try:
                estimates = vio.read_estimates(bag)
                truth = vio.read_truth(directory.expanduser() / "gazebo-poses.jsonl")
                matched, _ = vio.match(estimates, truth)
                if len(matched) >= 10:
                    source = np.array([[item[0][1], item[0][2], item[0][3]] for item in matched])
                    target = np.array([[item[1][1], item[1][2], item[1][3]] for item in matched])
                    rotation, translation, _ = vio.umeyama(source, target, with_scale=False)
                    aligned = source @ rotation.T + translation
                    error = np.linalg.norm(aligned - target, axis=1)
                    summary["vioSamples"] = len(matched)
                    summary["vioAteRmseM"] = round(vio.rmse(error), 3)
            except Exception as error:  # a missing or unreadable bag must not stop the comparison
                summary["vioNote"] = f"no VIO comparison: {error}"
        summaries.append(summary)
        print(f"{summary['dir']}: başlangıç {summary['start']}, süre {summary['durationS']} s, "
              f"yol {summary['pathM']} m, ATE {summary.get('vioAteRmseM', '-')}")

    starts = [item["start"] for item in summaries]
    start_spread = max(
        math.dist(first, second) for first in starts for second in starts
    )
    durations = [item["durationS"] for item in summaries]
    paths = [item["pathM"] for item in summaries]
    duration_spread = max(durations) - min(durations)
    path_spread = max(paths) - min(paths)

    print(f"\nbaşlangıç farkı {start_spread:.4f} m (sınır {START_SPREAD_M})")
    print(f"süre farkı {duration_spread:.2f} s (sınır {DURATION_SPREAD_S})")
    print(f"yol farkı {path_spread:.2f} m (sınır {PATH_SPREAD_M})")

    checks = [
        ("aynı başlangıç", start_spread <= START_SPREAD_M, f"{start_spread:.4f} m"),
        ("benzer süre", duration_spread <= DURATION_SPREAD_S, f"{duration_spread:.2f} s"),
        ("benzer yol", path_spread <= PATH_SPREAD_M, f"{path_spread:.2f} m"),
    ]
    for name, passed, detail in checks:
        print(f"{'PASS' if passed else 'FAIL'}  {name}  ({detail})")

    if args.json:
        Path(args.json).write_text(json.dumps({
            "runs": summaries,
            "spread": {"startM": round(start_spread, 4), "durationS": round(duration_spread, 2),
                       "pathM": round(path_spread, 2)},
            "thresholds": {"startM": START_SPREAD_M, "durationS": DURATION_SPREAD_S, "pathM": PATH_SPREAD_M},
            "checks": [{"check": name, "passed": passed, "detail": detail} for name, passed, detail in checks],
        }, indent=2, ensure_ascii=False))

    return 0 if all(passed for _, passed, _ in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
