"""Opt-in local PX4 SITL mission execution using the three telemetry workers."""
import asyncio
from contextlib import suppress
import logging
import math
import os
from pathlib import Path
import sys

import psycopg
from mavsdk.asyncio.plugins.action import ActionAsync

TELEMETRY = Path(__file__).resolve().parents[2] / "telemetry-service"
sys.path.insert(0, str(TELEMETRY))
import px4_fleet
import px4_telemetry
from repository import SitlRepository
from local_route import execute_local


async def wait_for(vehicle, repository, condition, seconds, *, require_active=True):
    async with asyncio.timeout(seconds):
        while True:
            if not await vehicle.is_connected():
                raise RuntimeError("PX4 connection lost")
            if require_active and not await repository.active():
                raise RuntimeError("Mission no longer active")
            result = await condition()
            if result:
                return result
            await asyncio.sleep(0.35)


def near(position, latitude, longitude, altitude):
    north = (position.latitude_deg - latitude) * 111195
    east = (position.longitude_deg - longitude) * 111195 * math.cos(math.radians(latitude))
    return math.hypot(north, east) <= 2 and abs(position.absolute_altitude_m - altitude) <= 2


async def execute(database_url, serial, vehicle, telemetry, transform, frame_id):
    mission_id = int(os.environ["PX4_SITL_MISSION_ID"])
    async with await psycopg.AsyncConnection.connect(database_url, autocommit=True,
                                                     connect_timeout=5) as db:
        repository = SitlRepository(db, mission_id, serial)
        run = await repository.claim()
        if not run:
            logging.info("%s has no pending run for mission %d", serial, mission_id)
            return

        action = ActionAsync(vehicle)
        armed = False
        takeoff_started = False
        try:
            async with asyncio.timeout(150):
                cells = await repository.route()
                if not cells:
                    raise RuntimeError("No cells assigned")
                if run["mission_frame_id"]:
                    await execute_local(repository, run, cells, vehicle, telemetry, transform, frame_id, wait_for)
                    return
                await wait_for(vehicle, repository, telemetry.health_all_ok, 20)
                if await telemetry.in_air() or await telemetry.armed():
                    raise RuntimeError("SITL vehicle is already armed or airborne")
                position = await telemetry.position()
                altitude = run["altitude_m"]
                absolute_target = position.absolute_altitude_m - position.relative_altitude_m + altitude
                await action.set_takeoff_altitude(float(altitude))
                await action.arm()
                armed = True
                takeoff_started = True
                await action.takeoff()

                async def climbed():
                    current = await telemetry.position()
                    return await telemetry.in_air() and current.relative_altitude_m >= altitude - 1

                await wait_for(vehicle, repository, climbed, 35)
                await repository.state("surveying")
                logging.info("%s airborne at survey altitude", serial)

                for cell in cells:
                    lat, lon = float(cell["latitude"]), float(cell["longitude"])
                    await action.goto_location(lat, lon, absolute_target, float("nan"))

                    async def reached():
                        return near(await telemetry.position(), lat, lon, absolute_target)

                    await wait_for(vehicle, repository, reached, 25)
                    await repository.visited(cell["visit_order"])
                    logging.info("%s reached grid cell %d", serial, cell["visit_order"])

                await repository.state("returning")
                await action.return_to_launch()

                async def on_ground():
                    return not await telemetry.in_air() and not await telemetry.armed()

                await wait_for(vehicle, repository, on_ground, 100, require_active=False)
                await repository.state("landed")
                logging.info("%s returned and disarmed", serial)
        except (Exception, asyncio.CancelledError) as error:
            try:
                async with asyncio.timeout(5):
                    if armed and await vehicle.is_connected():
                        if takeoff_started:
                            await action.return_to_launch()
                        else:
                            await action.disarm()
            except Exception:
                logging.warning("%s PX4 did not acknowledge recovery", serial)
            await repository.state("interrupted")
            logging.warning("%s SITL run interrupted: %s", serial, error or type(error).__name__)
            if isinstance(error, asyncio.CancelledError):
                raise


def main():
    mission_id = os.getenv("PX4_SITL_MISSION_ID", "")
    if not mission_id.isdecimal() or int(mission_id) <= 0:
        raise SystemExit("Set PX4_SITL_MISSION_ID to the prepared SITL mission")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if len(sys.argv) > 1:
        px4_telemetry.main(execute=execute)
    else:
        with suppress(KeyboardInterrupt, asyncio.CancelledError):
            asyncio.run(px4_fleet.main(subscriber=Path(__file__).resolve()))


if __name__ == "__main__":
    main()
