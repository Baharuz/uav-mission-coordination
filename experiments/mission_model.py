"""Shared geometry and energy constants for the six-cell survey mission.

Coordinates are metres in the Gazebo ENU frame (east, north), matching
`simulation/worlds/difficulty.json` and the Stage B mission. The three launch
points and the 2 x 3 cell survey area come from the same record.
"""
import math

LAUNCH_ENU = {
    "UAV-001": (0.0, 0.0),
    "UAV-002": (8.0, 0.0),
    "UAV-003": (0.0, 8.0),
}

# Survey area: east 0..6, north 5..14, 3 m cells, two columns and three rows.
CELL_CENTRES = {
    "UAV-001": [(1.5, 6.5), (1.5, 9.5)],
    "UAV-002": [(4.5, 6.5), (4.5, 9.5)],
    "UAV-003": [(1.5, 12.5), (4.5, 12.5)],
}

CRUISE_SPEED_MPS = 1.2
# Seconds of flight that consume a full battery, from the x500 endurance class
# used in the SITL runs.
ENDURANCE_S = 210.0
HOLD_PER_CELL_S = 8.0
TAKEOFF_S = 6.0
LANDING_S = 6.0

# Battery kept for the flight home and for unmodelled losses.
RESERVE_PERCENT = 12.0
# Horizontal position uncertainty measured in the Stage A EKF2 runs (metres).
HORIZONTAL_SIGMA_M = {"UAV-001": 0.168, "UAV-002": 0.169, "UAV-003": 0.170}
# One-sigma heading error after the EKF2 yaw update, in degrees.
HEADING_SIGMA_DEG = 2.5

# The plan expects these shares; the model is compared against them.
TARGET_ENERGY_PERCENT = {"UAV-001": 21.0, "UAV-002": 20.0, "UAV-003": 19.0}
ENERGY_TOLERANCE_PERCENT = 2.0


def distance(first, second):
    return math.hypot(second[0] - first[0], second[1] - first[1])


def route_legs(vehicle):
    """Ordered legs: launch -> first cell -> ... -> last cell -> launch."""
    points = [LAUNCH_ENU[vehicle], *CELL_CENTRES[vehicle], LAUNCH_ENU[vehicle]]
    return list(zip(points, points[1:]))


def route_length(vehicle):
    return sum(distance(start, end) for start, end in route_legs(vehicle))


def route_time(vehicle):
    """Seconds of flight: cruise, per-cell hold, take-off and landing."""
    return (
        route_length(vehicle) / CRUISE_SPEED_MPS
        + HOLD_PER_CELL_S * len(CELL_CENTRES[vehicle])
        + TAKEOFF_S
        + LANDING_S
    )


def energy_percent(vehicle):
    """Battery share used by the route at the documented endurance."""
    return route_time(vehicle) / ENDURANCE_S * 100.0


def all_vehicles():
    return sorted(LAUNCH_ENU)
