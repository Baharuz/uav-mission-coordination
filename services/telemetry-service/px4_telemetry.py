"""Read one local PX4 SITL vehicle and persist its latest telemetry."""
import argparse
import asyncio
from datetime import datetime, timezone
import logging
import math
import os
import signal
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from mavsdk.asyncio import ComponentType, Configuration, Mavsdk
from mavsdk.asyncio.plugins.telemetry import TelemetryAsync, TelemetryError
import psycopg

from ned_frame import load_transform
from px4_repository import Px4Repository

MAX_AGE_SECONDS = 6


async def collect(stream, measurements, field):
    loop = asyncio.get_running_loop()
    async for value in stream:
        measurements[field] = (value, loop.time(), datetime.now(timezone.utc))


async def request_rates(telemetry):
    for setter, rate in ((telemetry.set_rate_battery, 2),
                         (telemetry.set_rate_position_velocity_ned, 5),
                         (telemetry.set_rate_odometry, 5)):
        try:
            await asyncio.wait_for(setter(rate), timeout=3)
        except (TimeoutError, TelemetryError) as exc:
            logging.warning("PX4 telemetry rate request failed: %s", exc)


async def watch_connection(stream, measurements, telemetry):
    async for connected in stream:
        if not connected:
            measurements.clear()
        was_connected = measurements.get("connected")
        measurements["connected"] = connected
        if connected and not was_connected:
            await request_rates(telemetry)


def fresh(measurements, field, now):
    reading = measurements.get(field)
    return reading if reading and now - reading[1] < MAX_AGE_SECONDS else None


def horizontal_uncertainty(local_reading, odometry):
    if not local_reading or not odometry or abs(local_reading[1] - odometry[1]) > 1:
        return None
    covariance = odometry[0].pose_covariance
    values = covariance.covariance_matrix if covariance else ()
    if not values or len(values) != 21:
        return None
    north, east = values[0], values[6]
    if not all(math.isfinite(value) and value >= 0 for value in (north, east)):
        return None
    return math.hypot(math.sqrt(north), math.sqrt(east))


def get_sample(measurements, now, system_id, frame_id, transform=None):
    battery = fresh(measurements, "battery", now)
    in_air = measurements.get("in_air")
    if not measurements.get("connected") or not battery or not in_air:
        return None
    percent = battery[0].remaining_percent
    if not math.isfinite(percent) or not 0 <= percent <= 100:
        return None

    global_reading = fresh(measurements, "position", now)
    local_reading = fresh(measurements, "local", now)
    health = measurements.get("health")
    local_ok = bool(health and health[0].is_local_position_ok)
    if not global_reading and not local_reading:
        return None

    lat = lon = altitude = None
    if global_reading:
        position = global_reading[0]
        coords = (position.latitude_deg, position.longitude_deg, position.relative_altitude_m)
        if (all(map(math.isfinite, coords)) and -90 <= coords[0] <= 90
                and -180 <= coords[1] <= 180 and coords[2] < 999999.995):
            lat, lon, altitude = coords[0], coords[1], max(0, coords[2])

    north = east = down = None
    if local_reading:
        position = local_reading[0].position
        coords = (position.north_m, position.east_m, position.down_m)
        if all(map(math.isfinite, coords)):
            north, east, down = coords

    valid = local_ok and north is not None
    mission = transform.project(north, east, down) if valid and transform else (None, None, None)
    if valid and -down < 999999.995 and (altitude is None or not health[0].is_global_position_ok):
        altitude = max(0, -down)

    odometry = fresh(measurements, "odometry", now)
    uncertainty = horizontal_uncertainty(local_reading, odometry) if valid else None
    return dict(horizontal_uncertainty_m=uncertainty,
                uncertainty_received_at=odometry[2] if uncertainty is not None else None,
                uncertainty_source="PX4 ODOMETRY" if uncertainty is not None else None,
                lat=lat, lon=lon, altitude=altitude, battery=round(percent),
                in_air=in_air[0], observed_at=datetime.now(timezone.utc),
                north_m=north, east_m=east, down_m=down,
                coordinate_frame="LOCAL_NED" if local_reading else None,
                frame_id=frame_id if local_reading else None,
                measurement_timestamp=local_reading[2] if local_reading else None,
                position_valid=valid if local_reading else None, mav_system_id=system_id,
                mission_frame_id=transform.frame_id if valid and transform else None,
                mission_north_m=mission[0], mission_east_m=mission[1], mission_down_m=mission[2])


async def persist(repository, measurements, system_id, frame_id, transform):
    loop = asyncio.get_running_loop()
    previous = None
    connected = False
    while True:
        sample = get_sample(measurements, loop.time(), system_id, frame_id, transform)
        readings = tuple(measurements.get(field, (None, None))[1] for field in ("position", "local"))
        marker = (*readings, sample["position_valid"]) if sample else None
        if sample and marker != previous:
            await repository.record(sample)
            previous = marker
            connected = True
        elif not sample and connected:
            await repository.mark_disconnected()
            previous = None
            connected = False
        await asyncio.sleep(1)


async def run(database_url, serial, address, system_id, execute=None, transform=None):
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, asyncio.current_task().cancel)
    async with await psycopg.AsyncConnection.connect(database_url, autocommit=True,
                                                     connect_timeout=5) as db:
        repository = Px4Repository(db, serial)
        await repository.mark_disconnected()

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
            await request_rates(telemetry)
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(watch_connection(vehicle.is_connected_state(), measurements, telemetry))
                tasks.create_task(collect(telemetry.subscribe_position(), measurements, "position"))
                tasks.create_task(collect(telemetry.subscribe_battery(), measurements, "battery"))
                tasks.create_task(collect(telemetry.subscribe_in_air(), measurements, "in_air"))
                tasks.create_task(collect(telemetry.subscribe_position_velocity_ned(), measurements, "local"))
                tasks.create_task(collect(telemetry.subscribe_odometry(), measurements, "odometry"))
                tasks.create_task(collect(telemetry.subscribe_health(), measurements, "health"))
                frame_id = f"{serial}:ned:{uuid4().hex}"
                tasks.create_task(persist(repository, measurements, actual_id, frame_id, transform))
                if execute is not None:
                    tasks.create_task(execute(database_url, serial, vehicle, telemetry, transform, frame_id))
        finally:
            sdk.destroy()
            await repository.mark_disconnected()


def main(execute=None):
    load_dotenv(Path(__file__).resolve().with_name(".env"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", default="UAV-001")
    parser.add_argument("--address", default="udpin://127.0.0.1:14540")
    parser.add_argument("--system-id", type=int, default=1)
    parser.add_argument("--ned-frames", type=Path, default=os.getenv("PX4_NED_FRAMES"),
                        help="Optional mission-frame registration JSON")
    args = parser.parse_args()
    if not 1 <= args.system_id <= 255:
        parser.error("--system-id must be between 1 and 255.")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        parser.error("Set DATABASE_URL or configure services/telemetry-service/.env.")
    try:
        transform = load_transform(args.ned_frames, args.serial, args.system_id) if args.ned_frames else None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(f"Invalid NED registration: {exc}")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        asyncio.run(run(database_url, args.serial, args.address, args.system_id, execute=execute, transform=transform))
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass


if __name__ == "__main__":
    main()
