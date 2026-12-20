"""Run only the SITL startup/reset acceptance, with restartable per-run results.

This smoke runner never arms vehicles or marks a scientific experiment complete.
"""
import argparse
import csv
import fcntl
import json
import math
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ekf2-odometry"))
import verify


INSTANCES = (6, 7, 8)
POSITION_TOLERANCE_M = 0.25
BATTERY_TOLERANCE_PP = 1


def spawn(command, directory, env, log):
    with log.open("w", encoding="utf-8") as handle:
        return subprocess.Popen(command, cwd=directory, env=env,
                                stdout=handle, stderr=subprocess.STDOUT,
                                start_new_session=True)


def stop(process):
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)


def close_previous(db):
    rows = db.execute("""
        UPDATE missions SET status='cancelled'
        WHERE status='active' AND name LIKE 'reset-smoke:%'
        RETURNING id
        """).fetchall()
    return [row[0] for row in rows]


def initialize(row, package, attempt):
    """Start a fresh world and three PX4 instances; read initial truth and battery."""
    initial = json.loads(row["initial_state_json"])
    seed = int(row["seed"])
    env = os.environ.copy()
    env.update({
        "GZ_PARTITION": f"atlas-reset-{attempt.name}",
        "GZ_SIM_RESOURCE_PATH": f"{package}/share/gz/models:{package}/share/gz/worlds",
        "GZ_SIM_SERVER_CONFIG_PATH": str(package / "share/gz/server.config"),
        "GZ_SIM_SYSTEM_PLUGIN_PATH": str(package / "lib/gz/plugins"),
        "GZ_HOMEDIR": str(attempt),
        "GZ_LOG_PATH": str(attempt / "log"),
        "GZ_FUEL_CACHE_PATH": str(attempt / "fuel"),
    })
    (attempt / "log").mkdir()
    (attempt / "fuel").mkdir()
    world = spawn(["gz", "sim", "-s", "-r", "--seed", str(seed),
                   str(package / "share/gz/worlds/default.sdf")],
                  attempt, env, attempt / "gazebo.log")
    processes = []
    fleet = []
    gaze = None
    previous_partition = os.environ.get("GZ_PARTITION")
    os.environ["GZ_PARTITION"] = env["GZ_PARTITION"]
    try:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if world.poll() is not None:
                raise RuntimeError("Gazebo exited; inspect gazebo.log")
            try:
                topics = subprocess.check_output(["gz", "topic", "-l"], env=env,
                                                 text=True, timeout=8)
                if "/world/default/clock" in topics:
                    break
            except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
                pass
            time.sleep(0.3)
        else:
            raise TimeoutError("Gazebo clock not found")

        verify.SYSTEMS = tuple((vehicle["system_id"], 14540 + instance, f"x500_{instance}")
                               for vehicle, instance in zip(initial, INSTANCES))
        gaze = verify.Gazebo()
        fleet = [verify.Vehicle(*settings) for settings in verify.SYSTEMS]
        for vehicle, instance in zip(initial, INSTANCES):
            directory = attempt / f"vehicle-{instance}"
            directory.mkdir()
            (directory / "etc").symlink_to(package / "etc", target_is_directory=True)
            local_env = env | {
                "PX4_GZ_STANDALONE": "1", "PX4_SYS_AUTOSTART": "4001",
                "PX4_SIM_MODEL": "gz_x500", "PX4_GZ_WORLD": "default",
                "PX4_GZ_MODEL_POSE": f'{vehicle["launch_east_m"]},{vehicle["launch_north_m"]},{-vehicle["launch_down_m"]},0,0,0',
                "PX4_PARAM_MAV_SYS_ID": str(vehicle["system_id"]),
                "PX4_PARAM_EKF2_GPS_CTRL": "0", "PX4_PARAM_EKF2_EV_CTRL": "3",
                "PX4_PARAM_EKF2_HGT_REF": "3", "PX4_PARAM_EKF2_EV_NOISE_MD": "0",
                "PX4_PARAM_COM_RC_IN_MODE": "4",
            }
            processes.append(spawn([str(package / "bin/px4"), "-i", str(instance), "-d"],
                                   directory, local_env, attempt / f"px4-{instance}.log"))

        samples = {}
        deadline = time.monotonic() + 35
        last_heartbeat = 0
        rng = random.Random(seed)
        seed_probe = [rng.gauss(0, 1) for _ in range(6)]
        while time.monotonic() < deadline:
            now = time.monotonic()
            if any(process.poll() is not None for process in processes):
                raise RuntimeError("A PX4 process exited before initialization")
            for vehicle, expected in zip(fleet, initial):
                vehicle.read()
                if now - last_heartbeat >= 1:
                    vehicle.heartbeat()
                    vehicle.request()
                pose = gaze.sample(vehicle.model)
                if pose:
                    vehicle.vision(pose, 0, float(row["reported_odometry_std_per_axis_m"]))
                heartbeat = vehicle.messages.get("HEARTBEAT")
                battery_message = vehicle.messages.get("BATTERY_STATUS") or vehicle.messages.get("SYS_STATUS")
                battery = getattr(battery_message, "battery_remaining", -1)
                if (vehicle.serial not in samples and heartbeat and not vehicle.armed()
                        and 0 <= battery <= 100
                        and abs(battery - expected["initial_battery_pct"]) <= BATTERY_TOLERANCE_PP and pose
                        and all(vehicle.params.get(name) == value
                                for name, value in verify.PARAMETERS.items())):
                    planned = tuple(expected[key] for key in ("launch_north_m", "launch_east_m", "launch_down_m"))
                    error = math.dist(pose, planned)
                    if error <= POSITION_TOLERANCE_M:
                        samples[vehicle.serial] = {
                            "system_id": vehicle.system, "battery_pct": battery,
                            "planned_battery_pct": expected["initial_battery_pct"],
                            "planned_ned_m": planned, "observed_gazebo_ned_m": pose,
                            "position_error_m": error, "armed": vehicle.armed(),
                        }
            if now - last_heartbeat >= 1:
                last_heartbeat = now
            if len(samples) == len(initial):
                return {"gazebo_seed": seed, "gazebo_partition": env["GZ_PARTITION"],
                        "seed_probe": seed_probe, "vehicles": samples}
            time.sleep(0.07)
        for vehicle in fleet:
            message = vehicle.messages.get("BATTERY_STATUS") or vehicle.messages.get("SYS_STATUS")
            print("Initial diagnostic", vehicle.serial, "pose", gaze.sample(vehicle.model),
                  "battery", getattr(message, "battery_remaining", None),
                  "params", vehicle.params, flush=True)
        raise TimeoutError(f"Initial state not verified: {list(samples)}")
    finally:
        for vehicle in fleet:
            vehicle.link.close()
        for process in reversed(processes):
            stop(process)
        if gaze is not None:
            gaze.close()
        stop(world)
        if previous_partition is None:
            os.environ.pop("GZ_PARTITION", None)
        else:
            os.environ["GZ_PARTITION"] = previous_partition


def compare_initial_snapshots(baseline, candidate):
    if (baseline["gazebo_seed"] != candidate["gazebo_seed"]
            or baseline["seed_probe"] != candidate["seed_probe"]):
        raise RuntimeError("Paired initializations used different random seeds")
    differences = {}
    for serial, old in baseline["vehicles"].items():
        current = candidate["vehicles"][serial]
        if (tuple(old["planned_ned_m"]) != tuple(current["planned_ned_m"])
                or old["planned_battery_pct"] != current["planned_battery_pct"]
                or old["system_id"] != current["system_id"]):
            raise RuntimeError(f"Paired planned initial state differs for {serial}")
        distance = math.dist(old["observed_gazebo_ned_m"], current["observed_gazebo_ned_m"])
        battery_delta = abs(old["battery_pct"] - current["battery_pct"])
        if distance > POSITION_TOLERANCE_M or battery_delta > BATTERY_TOLERANCE_PP:
            raise RuntimeError(f"Paired measured initial state differs for {serial}")
        differences[serial] = {"position_difference_m": distance, "battery_difference_pp": battery_delta}
    return differences


def publish(destination, result):
    """Publish once without replacing an existing completed result."""
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent,
                                     delete=False) as handle:
        temporary = Path(handle.name)
        json.dump(result, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.link(temporary, destination)
    finally:
        temporary.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--group", required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--px4-package", type=Path, required=True)
    parser.add_argument("--max-runs", type=int)
    parser.add_argument("--interrupt-at", choices=["Y1", "Y2", "Y3", "Y4"])
    args = parser.parse_args()
    url = os.environ["DATABASE_URL"]
    if urlsplit(url).path != "/atlas_reset_resume":
        raise ValueError("Use the isolated atlas_reset_resume database")
    with args.manifest.open(encoding="utf-8", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["group_key"] == args.group]
    if len(rows) != 4 or any(row["map"] != "open" for row in rows):
        raise ValueError("The startup smoke requires one four-row open-map group")

    args.state_dir.mkdir(parents=True, exist_ok=True)
    completed_dir = args.state_dir / "completed"
    attempts_dir = args.state_dir / "attempts"
    completed_dir.mkdir(exist_ok=True)
    attempts_dir.mkdir(exist_ok=True)
    total = 0
    with (args.state_dir / "lock").open("a") as lock, psycopg.connect(url, autocommit=True) as db:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        for row in rows:
            destination = completed_dir / (row["run_key"] + ".json")
            if destination.exists():
                prior = json.loads(destination.read_text(encoding="utf-8"))
                if prior["manifest"] != row:
                    raise RuntimeError("Completed run differs from current manifest")
                print("SKIP completed", row["run_key"], flush=True)
                continue
            if args.max_runs is not None and total >= args.max_runs:
                print("PAUSE next", row["run_key"], flush=True)
                break

            closed = close_previous(db)
            print("CLOSED previous missions", closed, "START", row["run_key"], flush=True)
            mission_id, = db.execute("""
                INSERT INTO missions(name,status,created_by,started_at)
                VALUES (%s,'active',1,clock_timestamp()) RETURNING id
                """, ("reset-smoke:" + row["run_key"],)).fetchone()
            attempt = Path(tempfile.mkdtemp(prefix=row["run_key"] + "-", dir=attempts_dir)).resolve()
            snapshot = initialize(row, args.px4_package.resolve(), attempt)
            print("INITIAL verified", row["run_key"], json.dumps(snapshot), flush=True)
            for prior_file in sorted(completed_dir.glob(f'{row["group_key"]}-*.json')):
                prior = json.loads(prior_file.read_text(encoding="utf-8"))
                differences = compare_initial_snapshots(prior["initial_snapshot"], snapshot)
                print("PAIRED comparison", prior["manifest"]["run_key"], row["run_key"],
                      json.dumps(differences), flush=True)
            if args.interrupt_at == row["configuration"]:
                # Fixture for a controller interruption after startup and before completion.
                print("INTERRUPTED", row["run_key"], "mission", mission_id, flush=True)
                raise KeyboardInterrupt()
            db.execute("UPDATE missions SET status='completed',completed_at=clock_timestamp() WHERE id=%s",
                       (mission_id,))
            publish(destination, {"manifest": row, "mission_id": mission_id,
                                  "closed_previous_missions": closed,
                                  "initial_snapshot": snapshot, "status": "startup_verified"})
            total += 1
            print("COMPLETED startup smoke", row["run_key"], flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
