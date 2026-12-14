from datetime import datetime, timezone
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ned_frame import NedTransform
from px4_telemetry import get_sample


class NedTests(unittest.TestCase):
    def test_local_sample_without_gnss_uses_registered_mission_frame(self):
        stamp = datetime.now(timezone.utc)

        def reading(value):
            return (value, 10, stamp)

        measurements = {
            "connected": True,
            "battery": reading(SimpleNamespace(remaining_percent=80)),
            "in_air": reading(True),
            "health": reading(SimpleNamespace(is_local_position_ok=True, is_global_position_ok=False)),
            "local": reading(SimpleNamespace(position=SimpleNamespace(north_m=2, east_m=1, down_m=-3))),
        }
        transform = NedTransform("mission-ned", 10, 20, 1, 90)
        sample = get_sample(measurements, 11, 2, "UAV-002:local", transform)
        self.assertIsNone(sample["lat"])
        self.assertEqual(sample["altitude"], 3)
        self.assertEqual(sample["measurement_timestamp"], stamp)
        self.assertEqual(sample["mav_system_id"], 2)
        self.assertEqual(sample["frame_id"], "UAV-002:local")
        self.assertEqual(sample["mission_frame_id"], "mission-ned")
        self.assertTrue(sample["position_valid"])
        for axis, expected in zip(("north", "east", "down"), (9, 22, -2)):
            self.assertAlmostEqual(sample[f"mission_{axis}_m"], expected)

        measurements["health"][0].is_local_position_ok = False
        sample = get_sample(measurements, 11, 2, "UAV-002:local", transform)
        self.assertFalse(sample["position_valid"])
        self.assertIsNone(sample["mission_frame_id"])
        self.assertIsNone(get_sample(measurements, 16, 2, "UAV-002:local", transform))

    def test_common_target_round_trips_to_vehicle_ned(self):
        transform = NedTransform("mission-ned", 10, 20, 1, 90)
        for actual, expected in zip(transform.unproject(9, 22, -2), (2, 1, -3)):
            self.assertAlmostEqual(actual, expected)

    def test_existing_global_sample_without_local_stream(self):
        stamp = datetime.now(timezone.utc)
        measurements = {
            "connected": True,
            "battery": (SimpleNamespace(remaining_percent=73.2), 10, stamp),
            "in_air": (True, 10, stamp),
            "position": (SimpleNamespace(latitude_deg=41.5, longitude_deg=29.0,
                                         relative_altitude_m=11.0), 10, stamp),
        }
        sample = get_sample(measurements, 11, 1, "UAV-001:local")
        self.assertEqual((sample["lat"], sample["lon"], sample["altitude"], sample["battery"]),
                         (41.5, 29.0, 11.0, 73))
        self.assertIsNone(sample["measurement_timestamp"])
        self.assertIsNone(sample["position_valid"])
