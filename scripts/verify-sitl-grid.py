#!/usr/bin/env python3
"""Check three completed SITL flights and their actual PostgreSQL cells and altitude evidence."""
import argparse
import json
import os
import time
from urllib.request import Request, urlopen

import psycopg
from psycopg.rows import dict_row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mission_id", type=int)
    mission_id = parser.parse_args().mission_id
    url = os.environ.get("GATEWAY_URL", "http://127.0.0.1:3000")
    headers = {"x-api-key": os.environ["VIEWER_API_KEY"]}
    deadline = time.monotonic() + 175
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row) as db:
        while True:
            with urlopen(Request(f"{url}/api/missions/{mission_id}/sitl-grid", headers=headers),
                         timeout=5) as response:
                grid = json.load(response)
            runs = grid["runs"]
            assert [run["serial_number"] for run in runs] == ["UAV-001", "UAV-002", "UAV-003"]
            assert all(run["state"] != "interrupted" for run in runs), runs
            if all(run["state"] == "landed" for run in runs):
                break
            if time.monotonic() >= deadline:
                raise AssertionError(f"SITL landing timed out: {runs}")
            time.sleep(1)
        assert grid["cells"] and all(cell["visited_at"] for cell in grid["cells"]), grid["cells"]
        peaks = db.execute("""
            SELECT d.serial_number, d.px4_in_air, max(t.altitude_m) AS peak_m
            FROM sitl_mission_runs r JOIN drones d ON d.id = r.drone_id
            JOIN telemetry t ON t.mission_id = r.mission_id AND t.drone_id = r.drone_id
            WHERE r.mission_id = %s GROUP BY d.id ORDER BY d.serial_number
            """, (mission_id,)).fetchall()
        assert len(peaks) == 3
        for run, measured in zip(runs, peaks, strict=True):
            serial = run["serial_number"]
            owned = [cell for cell in grid["cells"] if cell["serial_number"] == serial]
            assert owned and measured["serial_number"] == serial and not measured["px4_in_air"]
            assert measured["peak_m"] >= run["altitude_m"] - 1
            print(f"{serial}: takeoff verified, {len(owned)} cells visited, "
                  f"peak={measured['peak_m']}m, returned and disarmed")
        print(f"PASS: mission {mission_id}, {len(grid['cells'])} visited cells, 3 landings")


if __name__ == "__main__":
    main()
