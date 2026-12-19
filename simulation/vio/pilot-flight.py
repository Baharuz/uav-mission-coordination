"""Generate a short, local SITL trajectory for independent VIO evaluation."""
import csv
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ekf2-odometry"))
import verify

if os.environ.get("GZ_PARTITION") != "rescue-vio-pilot":
    raise SystemExit("Use the isolated rescue-vio-pilot Gazebo partition.")

verify.SYSTEMS = ((1, 14549, "x500_mono_cam_9"),)
gazebo = verify.Gazebo()
vehicle = verify.Vehicle(*verify.SYSTEMS[0])
output = Path(sys.argv[1]).expanduser()
output.parent.mkdir(parents=True, exist_ok=True)
start = time.monotonic()
armed_by_script = False

def tick():
    vehicle.read()
    vehicle.heartbeat()
    truth = gazebo.sample(vehicle.model)
    if truth is not None and "HEARTBEAT" in vehicle.messages:
        # Reference pose drives PX4 only for this pilot. OpenVINS receives
        # image and IMU independently and has no access to this input.
        vehicle.vision(truth, 0.0, 0.05)
        vehicle.setpoint()
    time.sleep(0.07)
    return truth

def wait_for(condition, seconds, message):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        tick()
        if condition():
            return
    raise RuntimeError(message)

try:
    wait_for(lambda: "HEARTBEAT" in vehicle.messages, 20, "Missing SITL heartbeat")
    if vehicle.armed():
        raise RuntimeError("Vehicle already armed")
    vehicle.request()
    wait_for(lambda: verify.PARAMETERS.keys() <= vehicle.params.keys(), 15, "Missing EKF2 parameters")
    if any(vehicle.params[k] != v for k, v in verify.PARAMETERS.items()):
        raise RuntimeError(f"Unexpected EKF2 parameters: {vehicle.params}")
    wait_for(lambda: vehicle.estimate() and gazebo.sample(vehicle.model), 20, "No valid position")
    origin = vehicle.estimate()
    truth_origin = gazebo.sample(vehicle.model)
    if abs(truth_origin[0]) > 0.5 or abs(truth_origin[1]) > 0.5:
        raise RuntimeError("Vehicle outside expected launch area")
    vehicle.target = origin
    for _ in range(30):
        tick()
    vehicle.command(verify.MAV.MAV_CMD_DO_SET_MODE, 1, 6)
    wait_for(vehicle.offboard, 10, "Offboard rejected")
    vehicle.command(verify.MAV.MAV_CMD_COMPONENT_ARM_DISARM, 1)
    armed_by_script = True
    wait_for(vehicle.armed, 10, "Arm rejected")
    vehicle.target = (origin[0], origin[1], origin[2] - 2)
    wait_for(lambda: gazebo.sample(vehicle.model) is not None and gazebo.sample(vehicle.model)[2] < truth_origin[2] - 1.4, 20, "Takeoff not observed")
    print("Pilot airborne; OpenVINS runs independently of flight control.", flush=True)
    with output.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("elapsed_s", "target_n", "target_e", "truth_n", "truth_e", "truth_d"))
        for north, east in ((0, 0), (3, 0), (3, 2), (0, 2), (0, 0)):
            vehicle.target = (origin[0] + north, origin[1] + east, origin[2] - 2)
            print(f"Target north={north} east={east} altitude=2", flush=True)
            deadline = time.monotonic() + 6
            while time.monotonic() < deadline:
                truth = tick()
                if not vehicle.armed():
                    raise RuntimeError("Unexpected disarm during trajectory")
                if truth is not None:
                    writer.writerow((time.monotonic() - start, north, east, *truth))
                    handle.flush()
finally:
    try:
        if armed_by_script and vehicle.armed():
            vehicle.target = None
            vehicle.command(verify.MAV.MAV_CMD_NAV_LAND)
            wait_for(lambda: not vehicle.armed(), 30, "Landing/disarm not confirmed")
            print("Pilot disarmed after landing", flush=True)
    finally:
        gazebo.close()
