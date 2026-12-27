"""SITL-only acceptance of an early return with a controlled battery input."""
import asyncio
from contextlib import suppress
import logging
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


async def main():
    database_url = os.environ["DATABASE_URL"]
    # This fixture writes to its dedicated acceptance database.
    if urlsplit(database_url).path != "/atlas_energy_partial":
        raise ValueError("Use the isolated atlas_energy_partial database")

    done = asyncio.Event()
    completed = False

    async def execute(url, serial, vehicle, telemetry, transform, frame_id):
        nonlocal completed
        try:
            async with await psycopg.AsyncConnection.connect(url, autocommit=True) as db:
                repository = SitlRepository(db, 1, serial)
                run = await repository.claim()
                if not run:
                    raise RuntimeError("No pending acceptance run")
                cells = await repository.route()

                async def energy_decision():
                    visited, = await (await db.execute(
                        """SELECT count(*) FROM sitl_mission_cells
                           WHERE mission_id=%s AND drone_id=%s AND visited_at IS NOT NULL""",
                        (repository.mission_id, repository.drone_id)
                    )).fetchone()
                    injected_battery_pct = 30 if visited == 0 else 19
                    measured_battery = (await telemetry.battery()).remaining_percent
                    leave = injected_battery_pct < LOW_BATTERY_THRESHOLD
                    logging.info(
                        "%s visited=%s measured_battery=%s injected_battery=%s threshold=%s decision=%s",
                        serial, visited, measured_battery, injected_battery_pct,
                        LOW_BATTERY_THRESHOLD, "leave" if leave else "continue"
                    )
                    return leave

                await execute_local(repository, run, cells, vehicle, telemetry, transform,
                                    frame_id, wait_for, energy_decision=energy_decision)
                completed = True
        finally:
            done.set()

    registration = Path(__file__).with_name("ekf2-odometry") / "ned-frames.json"
    worker = asyncio.create_task(px4_telemetry.run(
        database_url, "UAV-001", "udpin://127.0.0.1:14849", 1,
        execute=execute, transform=load_transform(registration, "UAV-001", 1)
    ))
    signal = asyncio.create_task(done.wait())
    try:
        await asyncio.wait((worker, signal), timeout=150, return_when=asyncio.FIRST_COMPLETED)
        if worker.done():
            await worker
        if not completed:
            raise RuntimeError("Early-return acceptance did not finish")
    finally:
        signal.cancel()
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(main())
