"""Gazebo-only PX4 SITL test. Feed simulated vision and compare local NED to model truth."""
import argparse
from collections import deque
import csv
import json
import math
import os
import statistics
import struct
import subprocess
import threading
import time
from pathlib import Path

os.environ["MAVLINK20"] = "1"
from pymavlink import mavutil

PARTITION = "atlas-ekf2-vision"
TOPIC = "/world/default/pose/info"
SYSTEMS = ((1, 14543, "x500_3"), (2, 14544, "x500_4"), (3, 14545, "x500_5"))
MAV = mavutil.mavlink
PARAMETERS = {"EKF2_GPS_CTRL": 0, "EKF2_EV_CTRL": 3, "EKF2_HGT_REF": 3, "EKF2_EV_NOISE_MD": 0}
CASES = {
    "baseline": (0.0, 0.0, 0.05),
    "bias": (0.8, 0.0, 0.05),
    "delay": (0.0, 0.35, 0.05),
    "covariance": (0.0, 0.0, 0.60),
}


class Gazebo:
    def __init__(self):
        self.history = {model: deque(maxlen=250) for _, _, model in SYSTEMS}
        self.process = subprocess.Popen(
            ["gz", "topic", "-e", "--json-output", "-t", TOPIC], stdout=subprocess.PIPE, text=True)
        self.thread = threading.Thread(target=self.collect, daemon=True)
        self.thread.start()

    def collect(self):
        for line in self.process.stdout:
            try:
                poses = json.loads(line).get("pose", [])
            except json.JSONDecodeError:
                continue
            now = time.monotonic()
            for pose in poses:
                name = pose.get("name")
                if name in self.history:
                    xyz = pose.get("position", {})
                    ned = (xyz.get("y", 0.0), xyz.get("x", 0.0), -xyz.get("z", 0.0))
                    self.history[name].append((now, ned))

    def sample(self, model, delay=0):
        values = self.history[model].copy()
        if not values or time.monotonic() - values[-1][0] > 0.5:
            return None
        if delay == 0:
            return values[-1][1]
        cutoff = time.monotonic() - delay
        return next((value for stamp, value in reversed(values) if stamp <= cutoff), None)

    def close(self):
        self.process.terminate()
        self.process.wait(timeout=5)


class Vehicle:
    def __init__(self, system, port, model):
        self.system, self.model = system, model
        self.serial = f"UAV-{system:03d}"
        self.link = mavutil.mavlink_connection(f"udpin:127.0.0.1:{port}", source_system=245)
        self.messages = {}
        self.params = {}
        self.origin = None
        self.truth_origin = None
        self.vision_origin = None
        self.target = None

    def read(self):
        while message := self.link.recv_match(blocking=False):
            if message.get_srcSystem() != self.system or message.get_srcComponent() != MAV.MAV_COMP_ID_AUTOPILOT1:
                continue
            kind = message.get_type()
            self.messages[kind] = message
            if kind == "PARAM_VALUE":
                value = message.param_value
                if message.param_type == MAV.MAV_PARAM_TYPE_INT32:
                    value = struct.unpack("<i", struct.pack("<f", value))[0]
                self.params[message.param_id] = value
            if kind == "COMMAND_ACK" and message.command in (400, 176, 21):
                print(self.serial, "ACK", message.command, message.result, flush=True)

    def request(self):
        for name in PARAMETERS:
            if name not in self.params:
                self.link.mav.param_request_read_send(self.system, 1, name.encode(), -1)

    def command(self, command, *values):
        self.link.mav.command_long_send(self.system, 1, command, 0, *values, *([0] * (7-len(values))))

    def vision(self, ned, bias, stddev):
        covariance = [0.0] * 21
        for index in (0, 6, 11):
            covariance[index] = stddev ** 2
        for index in (15, 18, 20):
            covariance[index] = 0.1
        self.link.mav.vision_position_estimate_send(
            0, ned[0] + bias, ned[1], ned[2], 0.0, 0.0, 0.0, covariance, 0)

    def setpoint(self):
        if self.target is not None:
            self.link.mav.set_position_target_local_ned_send(
                int(time.monotonic() * 1000) & 0xffffffff, self.system, 1, MAV.MAV_FRAME_LOCAL_NED,
                0b110111111000, *self.target, 0, 0, 0, 0, 0, 0, 0, 0)

    def heartbeat(self):
        self.link.mav.heartbeat_send(MAV.MAV_TYPE_GCS, MAV.MAV_AUTOPILOT_INVALID, 0, 0, MAV.MAV_STATE_ACTIVE)

    def estimate(self):
        p = self.messages.get("LOCAL_POSITION_NED")
        return (p.x, p.y, p.z) if p else None

    def offboard(self):
        h = self.messages.get("HEARTBEAT")
        return bool(h and (h.custom_mode >> 16) & 255 == 6)

    def armed(self):
        h = self.messages.get("HEARTBEAT")
        return bool(h and h.base_mode & MAV.MAV_MODE_FLAG_SAFETY_ARMED)


def distance(a, b):
    return math.hypot(a[0]-b[0], a[1]-b[1])


def run(output):
    if os.environ.get("GZ_PARTITION") != PARTITION:
        raise SystemExit(f"Use the dedicated Gazebo partition {PARTITION}")
    gaze = Gazebo()
    fleet = [Vehicle(*settings) for settings in SYSTEMS]
    start = time.monotonic()

    def tick(bias=0, delay=0, stddev=0.05):
        for vehicle in fleet:
            vehicle.read()
            vehicle.heartbeat()
            if "HEARTBEAT" not in vehicle.messages:
                continue
            measurement = gaze.sample(vehicle.model, delay)
            if measurement is not None:
                if vehicle.vision_origin is None:
                    vehicle.vision_origin = measurement[:2]
                north, east, down = measurement
                origin_north, origin_east = vehicle.vision_origin
                vehicle.vision((north - origin_north, east - origin_east, down), bias, stddev)
            vehicle.setpoint()
        time.sleep(0.07)

    def wait_for(check, seconds, message):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            tick()
            if check():
                return
        raise RuntimeError(message)

    try:
        try:
            wait_for(
                lambda: all("HEARTBEAT" in v.messages for v in fleet),
                20,
                "Three matching local SITL heartbeats are required",
            )
        except RuntimeError as error:
            missing = ", ".join(v.serial for v in fleet if "HEARTBEAT" not in v.messages)
            raise RuntimeError(f"{error}. Missing: {missing}") from error
        for v in fleet:
            v.request()
            v.command(MAV.MAV_CMD_SET_MESSAGE_INTERVAL, MAV.MAVLINK_MSG_ID_ESTIMATOR_STATUS, 200000)
            v.command(MAV.MAV_CMD_SET_MESSAGE_INTERVAL, MAV.MAVLINK_MSG_ID_LOCAL_POSITION_NED, 100000)
        wait_for(lambda: all(PARAMETERS.keys() <= v.params.keys() for v in fleet), 10, "Parameter read timed out")
        for v in fleet:
            assert all(v.params[k] == value for k, value in PARAMETERS.items()), (v.serial, v.params)
            print(v.serial, "verified EKF2 parameters", v.params, flush=True)
        wait_for(lambda: all(v.estimate() and gaze.sample(v.model) for v in fleet), 20, "No local position estimate")
        for v in fleet:
            v.origin = v.estimate()
            v.truth_origin = gaze.sample(v.model)
            v.target = v.origin
        for _ in range(22):
            tick()
        for v in fleet:
            v.command(MAV.MAV_CMD_DO_SET_MODE, 1, 6)
        wait_for(lambda: all(v.offboard() for v in fleet), 10, "PX4 did not enter local offboard mode")
        for v in fleet:
            v.command(MAV.MAV_CMD_COMPONENT_ARM_DISARM, 1)
        wait_for(lambda: all(v.armed() for v in fleet), 10, "PX4 did not arm all vehicles in local mode")
        for v in fleet:
            v.target = (v.origin[0], v.origin[1], v.origin[2] - 2)
        wait_for(lambda: all(gaze.sample(v.model)[2] < v.truth_origin[2] - 1.4 for v in fleet),
                 18, "Not all three vehicles climbed in the local frame")
        print("Three vehicles climbed in local mode", flush=True)

        with output.open("w", newline="") as handle:
            out = csv.writer(handle)
            out.writerow(["case", "elapsed_s", "serial", "target_n", "target_e", "estimate_n",
                          "estimate_e", "truth_n", "truth_e", "estimate_error_m", "truth_target_error_m",
                          "horizontal_accuracy_m", "estimator_flags"])
            for scenario, (bias, delay, stddev) in CASES.items():
                # Return to the common starting target under the nominal measurement model.
                for v in fleet:
                    v.target = (v.origin[0], v.origin[1], v.origin[2] - 2)
                for _ in range(55):
                    tick()
                rows = {v.serial: [] for v in fleet}
                for north, east in ((2.0, 0), (2.0, 2.0), (0, 2.0), (0, 0)):
                    for v in fleet:
                        v.target = (v.origin[0] + north, v.origin[1] + east, v.origin[2] - 2)
                    until = time.monotonic() + 3.0
                    while time.monotonic() < until:
                        tick(bias, delay, stddev)
                        if not all(v.armed() for v in fleet):
                            raise RuntimeError("A vehicle left the test flight")
                        for v in fleet:
                            truth, position = gaze.sample(v.model), v.estimate()
                            if not truth or not position:
                                continue
                            estimate = tuple(value - offset for value, offset in zip(position, v.origin))
                            local_truth = tuple(value - offset for value, offset in zip(truth, v.truth_origin))
                            error = distance(estimate, local_truth)
                            target_error = distance((north, east), local_truth)
                            status = v.messages.get("ESTIMATOR_STATUS")
                            accuracy = status.pos_horiz_accuracy if status else ""
                            flags = status.flags if status else ""
                            rows[v.serial].append((error, target_error, accuracy))
                            out.writerow([scenario, f"{time.monotonic()-start:.3f}", v.serial, north, east,
                                          *estimate[:2], *local_truth[:2], error, target_error, accuracy, flags])
                for serial, values in rows.items():
                    errors, deviations, accuracy = zip(*values)
                    finite = [x for x in accuracy if isinstance(x, float) and math.isfinite(x)]
                    print(f"{scenario} {serial} samples={len(values)} "
                          f"estimate_rmse={math.sqrt(statistics.mean(x*x for x in errors)):.3f}m "
                          f"target_rmse={math.sqrt(statistics.mean(x*x for x in deviations)):.3f}m "
                          f"accuracy_median={statistics.median(finite) if finite else 'unavailable'}", flush=True)
    finally:
        for v in fleet:
            if v.armed():
                v.command(MAV.MAV_CMD_NAV_LAND)
                v.target = None
        try:
            wait_for(lambda: all(not v.armed() for v in fleet), 25, "Landing/disarm not confirmed")
            print("All three PX4 instances disarmed", flush=True)
        finally:
            gaze.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    run(args.csv)
