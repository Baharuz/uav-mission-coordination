"""Task 5.4: dump the PX4 parameters of a running SITL instance.

The plan asks for a dated parameter file, so the flight can be repeated with the
same settings later. This script reads the full parameter list over MAVLink and
writes it as JSON together with the time, the instance and the firmware values.

Only one MAVLink reader may be attached to the port at a time: run it before the
pilot, not during the flight.

    python3 simulation/vio/sitl-params.py --port 14549 --out docs/validation/pilot-params.json
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import time

from pymavlink import mavutil

# Same offset PX4 uses for its SITL MAVLink ports: 14540 + instance.
DEFAULT_PORT = 14549
INT32 = mavutil.mavlink.MAV_PARAM_TYPE_INT32


def collect(port, timeout=45.0):
    """Ask for the whole parameter list and return {name: value}."""
    link = mavutil.mavlink_connection(f"udpin:127.0.0.1:{port}", source_system=251)
    deadline = time.monotonic() + timeout
    heartbeat = None
    while time.monotonic() < deadline and heartbeat is None:
        heartbeat = link.recv_match(type="HEARTBEAT", blocking=False)
        if heartbeat is None:
            time.sleep(0.1)
    if heartbeat is None:
        raise SystemExit(f"No heartbeat on udpin:{port}; is the SITL instance running?")
    system = heartbeat.get_srcSystem()
    link.mav.param_request_list_send(system, 1)

    params = {}
    expected = None
    last_request = time.monotonic()
    while time.monotonic() < deadline:
        message = link.recv_match(type="PARAM_VALUE", blocking=False)
        if message is not None:
            value = message.param_value
            if message.param_type == INT32:
                value = struct.unpack("<i", struct.pack("<f", value))[0]
            params[message.param_id] = value
            expected = message.param_count or expected
            continue
        if expected is not None and len(params) >= expected:
            break
        # PX4 can drop the tail of a long list; ask again every five seconds.
        if time.monotonic() - last_request > 5.0:
            link.mav.param_request_list_send(system, 1)
            last_request = time.monotonic()
        time.sleep(0.02)
    return system, params, expected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--out", default=None)
    parser.add_argument("--timeout", type=float, default=45.0)
    args = parser.parse_args()

    system, params, expected = collect(args.port, args.timeout)
    stamp = datetime.now(timezone.utc)
    payload = {
        "capturedAt": stamp.isoformat(),
        "localTime": stamp.astimezone().isoformat(),
        "port": args.port,
        "system": system,
        "paramCount": len(params),
        "expectedCount": expected,
        "complete": expected is not None and len(params) >= expected,
        "parameters": dict(sorted(params.items())),
    }

    out = Path(args.out).expanduser() if args.out else Path.home() / f"px4-params-{stamp:%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2))

    keys = ("EKF2_GPS_CTRL", "EKF2_EV_CTRL", "EKF2_HGT_REF", "EKF2_EV_NOISE_MD", "MAV_SYS_ID", "SYS_AUTOSTART")
    print(f"{len(params)}/{expected} parametre yazıldı: {out}")
    for key in keys:
        if key in params:
            print(f"  {key} = {params[key]}")
    if not payload["complete"]:
        print("UYARI: parametre listesi eksik okundu")
    return 0 if payload["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
