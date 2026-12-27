"""Execute a registered local NED route in PX4 SITL."""
import asyncio
import logging
import math

from mavsdk.asyncio.plugins.action import ActionAsync
from mavsdk.asyncio.plugins.offboard import OffboardAsync, PositionNedYaw


async def execute_local(repository, run, cells, vehicle, telemetry, transform, frame_id, wait_for, *,
                        energy_decision=None):
    action = ActionAsync(vehicle)
    offboard = OffboardAsync(vehicle)
    armed = False

    async def position():
        sample = await repository.position()
        if (sample and sample["position_valid"] and sample["frame_id"] == frame_id
                and sample["mission_frame_id"] == run["mission_frame_id"]):
            return tuple(sample[key] for key in ("north_m", "east_m", "down_m"))
        return None

    async def go(target, timeout, *, require_active=True, settle=False):
        await offboard.set_position_ned(PositionNedYaw(*target, 0.0))

        async def reached():
            current = await position()
            if current is None or not await offboard.is_active():
                raise RuntimeError("Local position or offboard mode lost")
            if math.dist(current, target) >= (0.5 if settle else 1.0):
                return False
            if not settle:
                return True
            velocity = (await telemetry.position_velocity_ned()).velocity
            return math.hypot(velocity.north_m_s, velocity.east_m_s, velocity.down_m_s) < 0.35

        await wait_for(vehicle, repository, reached, timeout, require_active=require_active)

    async def landed():
        return not await telemetry.in_air() and not await telemetry.armed()

    try:
        if not transform or transform.frame_id != run["mission_frame_id"]:
            raise RuntimeError("Worker registration does not match the planned mission frame")
        if await telemetry.in_air() or await telemetry.armed():
            raise RuntimeError("SITL vehicle is already armed or airborne")
        home = await wait_for(vehicle, repository, position, 20)
        cruise_home = (home[0], home[1], home[2] - run["altitude_m"])
        cruise_down = transform.project(*cruise_home)[2]

        await offboard.set_position_ned(PositionNedYaw(*home, 0.0))
        await asyncio.sleep(1.2)
        await offboard.start()
        await action.arm()
        armed = True
        await go(cruise_home, 35)
        await repository.state("surveying")

        for cell in cells:
            if energy_decision is not None and await energy_decision():
                logging.info("%s energy decision requests local return before cell %d",
                             repository.serial, cell["visit_order"])
                break
            target = transform.unproject(float(cell["north_m"]), float(cell["east_m"]), cruise_down)
            await go(target, 25)
            await repository.visited(cell["visit_order"])
            logging.info("%s reached NED cell %d", repository.serial, cell["visit_order"])

        await repository.state("returning")
        await go(cruise_home, 35, require_active=False, settle=True)
        await action.land()
        await wait_for(vehicle, repository, landed, 60, require_active=False)
        await repository.state("landed")
        logging.info("%s returned to its local launch point and disarmed", repository.serial)
    except (Exception, asyncio.CancelledError):
        try:
            async with asyncio.timeout(5):
                if await vehicle.is_connected():
                    if armed:
                        await action.land()
                    elif await offboard.is_active():
                        await offboard.stop()
        except Exception:
            logging.warning("%s PX4 did not acknowledge offboard recovery", repository.serial)
        raise
