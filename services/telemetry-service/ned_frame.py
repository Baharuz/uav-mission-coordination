"""Explicit registration of PX4 local NED frames to a shared mission NED frame."""
from dataclasses import dataclass
import json
import math


@dataclass(frozen=True)
class NedTransform:
    frame_id: str
    north_m: float
    east_m: float
    down_m: float
    yaw_degrees: float

    def project(self, north, east, down):
        angle = math.radians(self.yaw_degrees)
        cosine, sine = math.cos(angle), math.sin(angle)
        return (
            self.north_m + cosine * north - sine * east,
            self.east_m + sine * north + cosine * east,
            self.down_m + down,
        )

    def unproject(self, north, east, down):
        angle = math.radians(self.yaw_degrees)
        cosine, sine = math.cos(angle), math.sin(angle)
        north -= self.north_m
        east -= self.east_m
        return (cosine * north + sine * east, -sine * north + cosine * east, down - self.down_m)


def load_transform(path, serial, system_id):
    config = json.loads(path.read_text())
    frame_id = config["mission_frame_id"]
    vehicle = config["vehicles"][serial]
    if not isinstance(frame_id, str) or not frame_id.strip():
        raise ValueError("mission_frame_id must be non-empty")
    if vehicle["mav_system_id"] != system_id:
        raise ValueError(f"NED registration does not match MAVLink system {system_id} for {serial}")
    values = tuple(float(vehicle[field]) for field in ("north_m", "east_m", "down_m", "yaw_degrees"))
    if not all(map(math.isfinite, values)):
        raise ValueError(f"NED registration must be finite for {serial}")
    return NedTransform(frame_id, *values)
