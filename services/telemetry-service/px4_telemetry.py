"""Read one local PX4 SITL vehicle and persist its latest telemetry."""
import argparse
import asyncio
from datetime import datetime, timezone
import logging
import math
import os
import signal
from pathlib import Path

from dotenv import load_dotenv
from mavsdk.asyncio import ComponentType, Configuration, Mavsdk
from mavsdk.asyncio.plugins.telemetry import TelemetryAsync
import psycopg

MAX_AGE_SECONDS = 6

WRITE_SAMPLE = """
WITH updated AS (
    UPDATE drones SET battery_percent = %(battery)s,
        status = CASE WHEN status = 'maintenance' THEN status
                      WHEN %(in_air)s THEN 'active' ELSE 'idle' END,
        px4_connected = true, px4_in_air = %(in_air)s,
        px4_last_seen = %(observed_at)s
    WHERE serial_number = %(serial)s
    RETURNING id
)
INSERT INTO telemetry (drone_id, latitude, longitude, altitude_m, battery_percent, recorded_at)
SELECT id, %(lat)s, %(lon)s, %(altitude)s, %(battery)s, %(observed_at)s FROM updated
"""


async def collect(stream, measurements, field):
    loop = asyncio.get_running_loop()
    async for value in stream:
        measurements[field] = (value, loop.time())


async def watch_connection(stream, measurements):
    async for connected in stream:
        if not connected:
            measurements.clear()
        measurements["connected"] = connected


def get_sample(measurements, now):
    if not measurements.get("connected"):
        return None

    fields = [measurements.get(field) for field in ("position", "battery", "in_air")]
    if any(field is None for field in fields):
        return None
    if any(now - field[1] >= MAX_AGE_SECONDS for field in fields[:2]):
        return None

    position, battery, in_air = [field[0] for field in fields]
    lat, lon, altitude = position.latitude_deg, position.longitude_deg, position.relative_altitude_m
    percent = battery.remaining_percent
    if not all(map(math.isfinite, (lat, lon, altitude, percent))):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and 0 <= percent <= 100):
        return None
    if altitude >= 999999.995:
        return None

    return dict(lat=lat, lon=lon, altitude=max(0, altitude), battery=round(percent),
                in_air=in_air, observed_at=datetime.now(timezone.utc))


async def persist(db, serial, measurements):
    loop = asyncio.get_running_loop()
    previous_position_at = None
    connected = False
    while True:
        sample = get_sample(measurements, loop.time())
        position_at = measurements.get("position", (None, None))[1]
        if sample and position_at != previous_position_at:
            result = await db.execute(WRITE_SAMPLE, dict(sample, serial=serial))
            if result.rowcount != 1:
                raise RuntimeError(f"Drone record disappeared: {serial}")
            previous_position_at = position_at
            connected = True
        elif not sample and connected:
            await db.execute("UPDATE drones SET px4_connected = false WHERE serial_number = %s",
                             (serial,))
            connected = False
        await asyncio.sleep(1)


async def run(database_url, serial, address, system_id):
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, asyncio.current_task().cancel)
    async with await psycopg.AsyncConnection.connect(database_url, autocommit=True,
                                                     connect_timeout=5) as db:
        result = await db.execute(
            "UPDATE drones SET px4_connected = false WHERE serial_number = %s", (serial,))
        if result.rowcount != 1:
            raise ValueError(f"No drone with serial number {serial}")

        sdk = Mavsdk(Configuration.create_with_component_type(ComponentType.GROUND_STATION))
        try:
            await sdk.add_any_connection(address)
            logging.info("Waiting on %s for MAVLink system %s (%s)", address, system_id, serial)
            vehicle = None
            while vehicle is None:
                vehicle = await sdk.first_autopilot(5.0)
            actual_id = await vehicle.get_system_id()
            if actual_id != system_id:
                raise ValueError(f"Expected MAVLink system {system_id}, received {actual_id}")

            telemetry = TelemetryAsync(vehicle)
            measurements = {"connected": await vehicle.is_connected()}
            logging.info("Connected to MAVLink system %s (%s)", actual_id, serial)
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(watch_connection(vehicle.is_connected_state(), measurements))
                tasks.create_task(collect(telemetry.subscribe_position(), measurements, "position"))
                tasks.create_task(collect(telemetry.subscribe_battery(), measurements, "battery"))
                tasks.create_task(collect(telemetry.subscribe_in_air(), measurements, "in_air"))
                tasks.create_task(persist(db, serial, measurements))
        finally:
            sdk.destroy()
            await db.execute("UPDATE drones SET px4_connected = false WHERE serial_number = %s",
                             (serial,))


def main():
    load_dotenv(Path(__file__).resolve().parents[1] / "api-gateway" / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", default="UAV-001")
    parser.add_argument("--address", default="udpin://127.0.0.1:14540")
    parser.add_argument("--system-id", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.system_id <= 255:
        parser.error("--system-id must be between 1 and 255.")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        parser.error("Set DATABASE_URL or configure services/api-gateway/.env.")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        asyncio.run(run(database_url, args.serial, args.address, args.system_id))
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass


if __name__ == "__main__":
    main()
