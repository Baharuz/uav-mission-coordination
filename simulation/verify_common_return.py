"""GNSS-denied SITL common-return acceptance in a dedicated test database."""
import argparse
import asyncio
from contextlib import suppress
from datetime import datetime, timezone
import logging
import math
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/mission-service/sitl"))
from fleet import wait_for, px4_telemetry
from local_route import execute_local
from repository import SitlRepository
from ned_frame import load_transform
from mission_handoff import LOW_BATTERY_THRESHOLD


MISSION_ID = 1
PORTS = {"UAV-001": 15043, "UAV-002": 15044, "UAV-003": 15045}


def classify(cause, landed_at, battery):
    if battery is not None and battery <= 0:
        return "energy_depleted"
    if landed_at is None:
        return "return_incomplete"
    if cause == "common":
        return "common_return"
    if cause == "early":
        return "early_return"
    return "return_incomplete"


class ReturnRepository(SitlRepository):
    return_started_at = None
    landed_at = None

    async def state(self, state):
        await super().state(state)
        if state in ("returning", "landed"):
            stamp, = await (await self.db.execute(
                """SELECT updated_at FROM sitl_mission_runs
                   WHERE mission_id=%s AND drone_id=%s""",
                (self.mission_id, self.drone_id)
            )).fetchone()
            if state == "returning":
                self.return_started_at = stamp
            else:
                self.landed_at = stamp


async def emit_event(url):
    async with await psycopg.AsyncConnection.connect(url, autocommit=True) as db:
        async with asyncio.timeout(100):
            while True:
                ready, = await (await db.execute("""
                    SELECT count(*) = 3 AND bool_and(
                        CASE WHEN r.drone_id = 1 THEN r.state = 'landed'
                        ELSE r.state = 'surveying' AND EXISTS (
                          SELECT FROM sitl_mission_cells c WHERE c.mission_id = r.mission_id
                          AND c.drone_id = r.drone_id AND c.visited_at IS NOT NULL
                        ) END)
                    FROM sitl_mission_runs r WHERE r.mission_id = %s
                    """, (MISSION_ID,))).fetchone()
                if ready:
                    break
                await asyncio.sleep(0.3)
        statement = """INSERT INTO sitl_common_return_event(mission_id,reason)
            VALUES (%s,'controlled common return acceptance')
            ON CONFLICT (mission_id) DO NOTHING RETURNING issued_at"""
        issued = await (await db.execute(statement, (MISSION_ID,))).fetchone()
        assert issued is not None
        duplicate = await (await db.execute(statement, (MISSION_ID,))).fetchone()
        assert duplicate is None
        print("Common return issued once:", issued[0].isoformat(), flush=True)


async def worker(url, serial):
    done = asyncio.Event()
    result = None

    async def execute(database_url, serial, vehicle, telemetry, transform, frame_id):
        nonlocal result
        cause = None
        battery = battery_at = error = None
        try:
            async with await psycopg.AsyncConnection.connect(database_url, autocommit=True) as db:
                repository = ReturnRepository(db, MISSION_ID, serial)
                run = await repository.claim()
                if not run:
                    raise RuntimeError("No pending test run")
                cells = await repository.route()

                async def return_decision():
                    nonlocal cause
                    visited, = await (await db.execute(
                        """SELECT count(*) FROM sitl_mission_cells WHERE mission_id=%s
                           AND drone_id=%s AND visited_at IS NOT NULL""",
                        (MISSION_ID, repository.drone_id)
                    )).fetchone()
                    if not visited:
                        return False
                    if serial == "UAV-001":
                        injected_pct = 19
                        if injected_pct < LOW_BATTERY_THRESHOLD:
                            cause = "early"
                            logging.info("%s injected battery %s -> early return", serial, injected_pct)
                            return True
                    async with asyncio.timeout(100):
                        while True:
                            if not await vehicle.is_connected():
                                raise RuntimeError("Connection lost while waiting for common return")
                            event = await (await db.execute(
                                "SELECT issued_at FROM sitl_common_return_event WHERE mission_id=%s",
                                (MISSION_ID,)
                            )).fetchone()
                            if event:
                                cause = "common"
                                logging.info("%s received common return at %s", serial, event[0])
                                return True
                            await asyncio.sleep(0.25)

                try:
                    await execute_local(repository, run, cells, vehicle, telemetry, transform,
                                        frame_id, wait_for, energy_decision=return_decision)
                except Exception as exc:
                    error = str(exc) or type(exc).__name__
                    await repository.state("interrupted")
                try:
                    if await vehicle.is_connected():
                        async with asyncio.timeout(3):
                            reading = (await telemetry.battery()).remaining_percent
                            if math.isfinite(reading) and 0 <= reading <= 100:
                                battery = reading
                                battery_at = datetime.now(timezone.utc)
                except Exception:
                    logging.warning("%s final battery sample unavailable", serial)
                result = classify(cause, repository.landed_at, battery)
                await db.execute("""
                    INSERT INTO sitl_return_outcomes
                      (mission_id,drone_id,classification,return_started_at,landed_at,
                       remaining_battery_pct,battery_received_at,error_reason)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                    """, (MISSION_ID, repository.drone_id, result, repository.return_started_at,
                          repository.landed_at, battery, battery_at, error))
                logging.info("%s classification=%s landing=%s battery=%s",
                             serial, result, repository.landed_at, battery)
        finally:
            done.set()

    registration = Path(__file__).with_name("ekf2-odometry") / "ned-frames.json"
    system_id = int(serial[-1])
    task = asyncio.create_task(px4_telemetry.run(
        url, serial, f"udpin://127.0.0.1:{PORTS[serial]}", system_id, execute=execute,
        transform=load_transform(registration, serial, system_id)
    ))
    signal = asyncio.create_task(done.wait())
    try:
        await asyncio.wait((task, signal), timeout=165, return_when=asyncio.FIRST_COMPLETED)
        if task.done():
            await task
        if result not in ("early_return", "common_return"):
            raise RuntimeError(f"Return acceptance failed: {serial} {result}")
    finally:
        signal.cancel()
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--emit", action="store_true")
    action.add_argument("--serial", choices=PORTS)
    args = parser.parse_args()
    url = os.environ["DATABASE_URL"]
    if urlsplit(url).path != "/atlas_common_return":
        raise ValueError("Use the isolated atlas_common_return database")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(emit_event(url) if args.emit else worker(url, args.serial))
