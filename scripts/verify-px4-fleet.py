#!/usr/bin/env python3
"""Verify the three local PX4 readers against PostgreSQL and the REST fleet."""
import argparse
from datetime import datetime
import json
import os
import time
from urllib.request import Request, urlopen

import psycopg
from psycopg.rows import dict_row

SERIALS = ["UAV-001", "UAV-002", "UAV-003"]
STOPPED = "UAV-002"
ACTIVE = [serial for serial in SERIALS if serial != STOPPED]
QUERY = """
SELECT f.serial_number, f.id, f.px4_connected, f.px4_last_seen, t.recorded_at,
       t.latitude, t.longitude, t.altitude_m, t.battery_percent,
       (SELECT count(*) FROM telemetry h WHERE h.drone_id = f.id) AS sample_count
FROM v_fleet_status f JOIN v_latest_telemetry t ON t.drone_id = f.id
WHERE f.serial_number = ANY(%s)
"""


def read_pair(db):
    url = os.environ.get("GATEWAY_URL", "http://127.0.0.1:3000") + "/api/fleet"
    request = Request(url, headers={"x-api-key": os.environ["VIEWER_API_KEY"]})
    with urlopen(request, timeout=3) as response:
        api = {item["serial_number"]: item for item in json.load(response)}
    rows = db.execute(QUERY, (SERIALS,)).fetchall()
    fleet = {row["serial_number"]: row for row in rows}
    if set(fleet) != set(SERIALS) or not all(serial in api for serial in SERIALS):
        return None
    for serial, row in fleet.items():
        rest = api[serial]
        # PostgreSQL keeps microseconds; the Gateway serializes milliseconds.
        at = row["recorded_at"]
        at = at.replace(microsecond=at.microsecond // 1000 * 1000)
        if not rest["last_seen"] or (
            rest["id"], rest["px4_connected"], datetime.fromisoformat(rest["last_seen"]),
            rest["altitude_m"], rest["battery_percent"],
        ) != (
            str(row["id"]), row["px4_connected"], at, str(row["altitude_m"]), row["battery_percent"],
        ):
            return None
    return fleet


def wait_for(db, condition, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        fleet = read_pair(db)
        if fleet and condition(fleet):
            return fleet
        time.sleep(0.2)
    raise AssertionError("Timed out waiting for a matching PostgreSQL and REST snapshot")


def show(label, fleet):
    for serial in SERIALS:
        row = fleet[serial]
        print(f'{label} {serial} drone_id={row["id"]} connected={row["px4_connected"]} '
              f'rows={row["sample_count"]} last_seen={row["recorded_at"].isoformat()} '
              f'lat={row["latitude"]} lon={row["longitude"]} alt={row["altitude_m"]} '
              f'battery={row["battery_percent"]}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reconnect", action="store_true", help="Also verify the stopped vehicle resumes")
    args = parser.parse_args()
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row) as db:
        live = wait_for(db, lambda rows: all(row["px4_connected"] for row in rows.values()))
        before = wait_for(db, lambda rows: all(
            row["px4_connected"] and row["sample_count"] > live[serial]["sample_count"]
            and row["recorded_at"] == row["px4_last_seen"]
            for serial, row in rows.items()
        ))
        assert len({(row["latitude"], row["longitude"]) for row in before.values()}) == 3
        show("BEFORE", before)
        print(f"READY: stop only PX4 instance 1 ({STOPPED}); keep Gazebo and all readers running", flush=True)
        cut = wait_for(db, lambda rows: rows[STOPPED]["px4_connected"] is False and all(
            rows[serial]["px4_connected"] for serial in ACTIVE
        ), timeout=60)
        for tick in range(4):
            time.sleep(2)
            current = wait_for(db, lambda rows: rows[STOPPED]["px4_connected"] is False, timeout=4)
            assert current[STOPPED] == cut[STOPPED], "Disconnected drone's last sample changed"
            for serial in ACTIVE:
                assert current[serial]["px4_connected"] is True
                previous = cut if tick == 0 else last
                assert current[serial]["sample_count"] > previous[serial]["sample_count"], serial
                assert current[serial]["recorded_at"] > previous[serial]["recorded_at"], serial
            last = current
        show("AFTER", last)

        for serial in ACTIVE:
            result = db.execute("""
                SELECT max(gap) AS max_gap FROM (
                  SELECT recorded_at - lag(recorded_at) OVER (ORDER BY recorded_at) AS gap
                  FROM telemetry WHERE drone_id = %s AND recorded_at BETWEEN %s AND %s
                ) samples
                """, (last[serial]["id"], before[serial]["recorded_at"], last[serial]["recorded_at"])).fetchone()
            max_gap = result["max_gap"].total_seconds()
            assert max_gap < 3, f"{serial}: sample gap {max_gap:.3f}s"
            print(f"{serial} maximum recorded sample gap: {max_gap:.3f}s")
        print("PASS: correct serials, PostgreSQL/REST agree, disconnected sample retained, both peers kept updating",
              flush=True)
        if args.reconnect:
            print(f"READY: restart only PX4 instance 1 ({STOPPED})", flush=True)
            reconnected = wait_for(db, lambda rows: all(rows[serial]["px4_connected"]
                and rows[serial]["sample_count"] > last[serial]["sample_count"] for serial in SERIALS),
                timeout=90)
            show("RECONNECTED", reconnected)
            print("PASS: all three streams resumed or continued under the same serials", flush=True)


if __name__ == "__main__":
    main()
