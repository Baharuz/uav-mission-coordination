"""Run the existing PX4 subscriber independently for each of three SITL vehicles."""
import asyncio
import logging
from pathlib import Path
import signal
import sys

VEHICLES = (
    ("UAV-001", 1, "udpin://127.0.0.1:14540"),
    ("UAV-002", 2, "udpin://127.0.0.1:14541"),
    ("UAV-003", 3, "udpin://127.0.0.1:14542"),
)
SUBSCRIBER = Path(__file__).with_name("px4_telemetry.py")


async def supervise(serial, system_id, address, subscriber=None):
    while True:
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-u", str(subscriber or SUBSCRIBER),
            "--serial", serial, "--system-id", str(system_id), "--address", address,
        )
        try:
            code = await process.wait()
            logging.error("%s subscriber exited (%s); retrying in 5 seconds", serial, code)
        finally:
            if process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=10)
                except asyncio.TimeoutError:
                    process.kill()
                    await process.wait()
        await asyncio.sleep(5)


async def main(subscriber=None):
    loop = asyncio.get_running_loop()
    parent = asyncio.current_task()
    # Children receive SIGTERM from us so they can mark only their own row offline.
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, parent.cancel)
    async with asyncio.TaskGroup() as tasks:
        for vehicle in VEHICLES:
            tasks.create_task(supervise(*vehicle, subscriber=subscriber))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
