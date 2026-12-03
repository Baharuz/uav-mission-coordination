"""Exercise real child processes without requiring Gazebo, MAVSDK or PostgreSQL."""
import asyncio
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('px4_fleet', Path(__file__).parents[1] / 'px4_fleet.py')
fleet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fleet)


class FleetTests(unittest.IsolatedAsyncioTestCase):
    async def test_mapping_failure_isolation_and_shutdown(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            worker = root / 'worker.py'
            worker.write_text('''import argparse, os, time
from pathlib import Path
p = argparse.ArgumentParser()
p.add_argument('--serial'); p.add_argument('--system-id'); p.add_argument('--address')
a = p.parse_args()
root = Path(__file__).parent
(root / a.serial).write_text(f'{os.getpid()} {a.system_id} {a.address}')
if a.serial == 'UAV-002':
    raise SystemExit(1)
while True:
    time.sleep(0.1)
''')
            processes = []
            original_spawn = asyncio.create_subprocess_exec

            async def spawn(*args):
                process = await original_spawn(*args)
                processes.append(process)
                return process

            with patch.object(fleet, 'SUBSCRIBER', worker), patch.object(
                fleet.asyncio, 'create_subprocess_exec', spawn
            ):
                tasks = [asyncio.create_task(fleet.supervise(*v)) for v in fleet.VEHICLES]
                try:
                    async with asyncio.timeout(3):
                        while not all((root / v[0]).exists() for v in fleet.VEHICLES):
                            await asyncio.sleep(0.02)
                        while not any(p.returncode == 1 for p in processes):
                            await asyncio.sleep(0.02)
                    self.assertEqual(sum(p.returncode is None for p in processes), 2)
                    for serial, system_id, address in fleet.VEHICLES:
                        self.assertEqual((root / serial).read_text().split()[1:],
                                         [str(system_id), address])
                    async with asyncio.timeout(7):
                        while len(processes) < 4:
                            await asyncio.sleep(0.05)
                    self.assertEqual(sum(p.returncode is None for p in processes[:3]), 2)
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
                self.assertTrue(all(p.returncode is not None for p in processes))


if __name__ == '__main__':
    unittest.main()
