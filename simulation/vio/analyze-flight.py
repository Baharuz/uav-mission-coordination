"""Compare OpenVINS /poseimu output with Gazebo ground truth for one pilot flight.

Usage (ROS 2 environment sourced, as for run-pilot.sh):

    python3 simulation/vio/analyze-flight.py ~/rescue-vio-flight-XXXXXX [--csv errors.csv]

The estimator publishes in its own gravity-aligned frame, so the trajectory is
aligned to the Gazebo truth with a rigid transform (rotation and translation)
before the error is measured. A similarity fit is reported only to show the
scale error of the VIO solution.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from rosbag2_py import ConverterOptions, SequentialReader, StorageOptions
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message

MODEL = "x500_mono_cam_9"
MAX_STAMP_GAP_S = 0.05


def read_estimates(bag_dir):
    """Return (stamp, north, east, down) rows from /poseimu in the VIO frame."""
    reader = SequentialReader()
    reader.open(
        StorageOptions(uri=str(bag_dir), storage_id="mcap"),
        ConverterOptions(input_serialization_format="cdr", output_serialization_format="cdr"),
    )
    types = {t.name: t.type for t in reader.get_all_topics_and_types()}
    if "/poseimu" not in types:
        raise SystemExit("No /poseimu topic in the bag; the estimator never published a pose.")
    message_type = get_message(types["/poseimu"])
    rows = []
    while reader.has_next():
        topic, data, _ = reader.read_next()
        if topic != "/poseimu":
            continue
        msg = deserialize_message(data, message_type)
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        position = msg.pose.pose.position
        rows.append((stamp, position.x, position.y, position.z))
    return rows


def read_truth(jsonl_path, model=MODEL):
    """Return (stamp, north, east, down) rows from Gazebo pose/info in NED."""
    rows = []
    with open(jsonl_path) as handle:
        for line in handle:
            if model not in line:
                continue
            entry = json.loads(line)
            stamp = entry.get("header", {}).get("stamp", {})
            seconds = int(stamp.get("sec", 0)) + int(stamp.get("nsec", 0)) * 1e-9
            for pose in entry.get("pose", []):
                if pose["name"] != model:
                    continue
                position = pose.get("position", {})
                # Gazebo publishes ENU; the fleet frame is NED.
                rows.append((seconds, position.get("y", 0.0), position.get("x", 0.0), -position.get("z", 0.0)))
                break
    rows.sort()
    return rows


def match(estimates, truth):
    """Pair each estimate with the closest truth sample and return it with the gap."""
    matched = []
    gaps = []
    index = 0
    for row in estimates:
        while index + 1 < len(truth) and truth[index + 1][0] <= row[0]:
            index += 1
        candidates = [truth[i] for i in (index - 1, index, index + 1) if 0 <= i < len(truth)]
        best = min(candidates, key=lambda item: abs(item[0] - row[0]))
        gap = abs(best[0] - row[0])
        gaps.append(gap)
        if gap <= MAX_STAMP_GAP_S:
            matched.append((row, best))
    return matched, gaps


def umeyama(source, target, with_scale):
    """Least-squares rotation/translation (and optional scale) from source to target."""
    count = len(source)
    source_mean = source.mean(axis=0)
    target_mean = target.mean(axis=0)
    covariance = ((target - target_mean).T @ (source - source_mean)) / count
    u, singular, vt = np.linalg.svd(covariance)
    correction = np.eye(3)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        correction[2, 2] = -1.0
    rotation = u @ correction @ vt
    if with_scale:
        variance = ((source - source_mean) ** 2).sum() / count
        scale = float((singular * np.diag(correction)).sum() / variance)
    else:
        scale = 1.0
    translation = target_mean - scale * rotation @ source_mean
    return rotation, translation, scale


def rmse(values):
    return float(np.sqrt((np.asarray(values) ** 2).mean()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flight_dir", type=Path, help="rescue-vio-flight-* directory")
    parser.add_argument("--csv", type=Path, default=None, help="optional per-sample error CSV")
    args = parser.parse_args()

    flight = args.flight_dir.expanduser()
    estimates = read_estimates(flight / "odometry")
    truth = read_truth(flight / "gazebo-poses.jsonl")
    if len(estimates) < 10:
        raise SystemExit(f"Only {len(estimates)} estimates; not enough for a comparison.")

    takeoff = next((row[0] for row in truth if row[3] < -0.3), None)
    print(f"estimates: {len(estimates)}  {estimates[0][0]:.3f}..{estimates[-1][0]:.3f} s (sim time)")
    print(f"truth samples: {len(truth)}  {truth[0][0]:.3f}..{truth[-1][0]:.3f} s (sim time)")
    if takeoff is not None:
        print(f"takeoff at {takeoff:.3f} s; first estimate {estimates[0][0] - takeoff:+.3f} s later")

    matched, gaps = match(estimates, truth)
    print(f"matched samples: {len(matched)}  largest stamp gap {max(gaps) * 1000:.1f} ms")
    if len(matched) < 10:
        raise SystemExit("Too few matched samples; check the clock bridge.")

    source = np.array([item[0][1:4] for item in matched])
    target = np.array([item[1][1:4] for item in matched])

    rotation, translation, _ = umeyama(source, target, with_scale=False)
    aligned = source @ rotation.T + translation
    rigid_error = np.linalg.norm(aligned - target, axis=1)
    scaled_rotation, scaled_translation, scale = umeyama(source, target, with_scale=True)
    similarity_error = np.linalg.norm(source @ scaled_rotation.T * scale + scaled_translation - target, axis=1)

    print("\n--- alignment ---")
    print(f"rigid (scale 1) ATE RMSE {rmse(rigid_error):.3f} m  median {np.median(rigid_error):.3f}  max {rigid_error.max():.3f}")
    print(f"similarity ATE RMSE {rmse(similarity_error):.3f} m  estimated scale {scale:.4f}")
    residuals = aligned - target
    print("rigid per-axis RMSE: " + "  ".join(
        f"{axis} {rmse(residuals[:, i]):.3f} m" for i, axis in enumerate("NED")))

    span = target.max(axis=0) - target.min(axis=0)
    print(f"truth span N/E/D {span[0]:.2f} / {span[1]:.2f} / {span[2]:.2f} m")
    print(f"truth path length {np.linalg.norm(np.diff(target, axis=0), axis=1).sum():.2f} m")
    half = len(matched) // 2
    print(f"second half ATE RMSE {rmse(np.linalg.norm(residuals[half:], axis=1)):.3f} m")

    if args.csv:
        with args.csv.open("w") as handle:
            handle.write("stamp_s,est_n,est_e,est_d,truth_n,truth_e,truth_d,error_m\n")
            for (estimate, target_row), north_east_down, error in zip(matched, aligned, rigid_error):
                north, east, down = north_east_down
                handle.write(
                    f"{estimate[0]:.3f},{north:.4f},{east:.4f},{down:.4f},"
                    f"{target_row[1]:.4f},{target_row[2]:.4f},{target_row[3]:.4f},{error:.4f}\n")
        print(f"per-sample errors written to {args.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
