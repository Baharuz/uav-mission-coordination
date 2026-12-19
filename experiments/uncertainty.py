"""Task 3.4: route uncertainty for the six-cell survey mission.

Each leg is flown with a heading error and a small odometry scale error, and the
EKF horizontal uncertainty is added when a cell is reached. Two thousand routes
are sampled with a fixed seed, so the same numbers come out on every machine.
"""
from dataclasses import dataclass
import math
import random
import statistics

import mission_model as model

SAMPLES = 2000
SEED = 2026
# Odometry scale error over one leg, as a fraction of the leg length.
SCALE_SIGMA = 0.02
# Half a cell is 1.5 m: a position further away than this is a cell miss.
CELL_MISS_M = 1.5
# A vehicle may not be handed work when its 95% radius is larger than this.
MAX_RADIUS_M = 2.0


@dataclass(frozen=True)
class CellUncertainty:
    vehicle: str
    cell: int
    east: float
    north: float
    sigma_east: float
    sigma_north: float
    radius_95: float
    miss_probability: float


@dataclass(frozen=True)
class VehicleUncertainty:
    vehicle: str
    cells: list
    worst_radius_95: float
    worst_miss_probability: float

    @property
    def acceptable(self):
        return self.worst_radius_95 <= MAX_RADIUS_M


def sample_route(vehicle, rng):
    """Return the positions where the vehicle believes it reached each cell."""
    sigma = model.HORIZONTAL_SIGMA_M[vehicle]
    yaw = math.radians(model.HEADING_SIGMA_DEG)
    east, north = model.LAUNCH_ENU[vehicle]
    reached = []
    for start, end in model.route_legs(vehicle)[:-1]:  # legs to the cells only
        leg = model.distance(start, end)
        bearing = math.atan2(end[1] - start[1], end[0] - start[0])
        flown = leg * (1.0 + rng.gauss(0.0, SCALE_SIGMA))
        heading = bearing + rng.gauss(0.0, yaw)
        east += flown * math.cos(heading) + rng.gauss(0.0, sigma)
        north += flown * math.sin(heading) + rng.gauss(0.0, sigma)
        reached.append((east, north))
    return reached


def measure_vehicle(vehicle):
    rng = random.Random(SEED)
    samples = [sample_route(vehicle, rng) for _ in range(SAMPLES)]
    cells = []
    for index, centre in enumerate(model.CELL_CENTRES[vehicle]):
        points = [sample[index] for sample in samples]
        east = [point[0] for point in points]
        north = [point[1] for point in points]
        mean = (statistics.fmean(east), statistics.fmean(north))
        distances = sorted(math.hypot(p[0] - mean[0], p[1] - mean[1]) for p in points)
        radius_95 = distances[int(0.95 * len(distances)) - 1]
        miss = sum(1 for point in points if model.distance(point, centre) > CELL_MISS_M) / len(points)
        cells.append(
            CellUncertainty(
                vehicle=vehicle,
                cell=index + 1,
                east=centre[0],
                north=centre[1],
                sigma_east=statistics.pstdev(east),
                sigma_north=statistics.pstdev(north),
                radius_95=radius_95,
                miss_probability=miss,
            )
        )
    return VehicleUncertainty(
        vehicle=vehicle,
        cells=cells,
        worst_radius_95=max(cell.radius_95 for cell in cells),
        worst_miss_probability=max(cell.miss_probability for cell in cells),
    )


def measure_all():
    return [measure_vehicle(vehicle) for vehicle in model.all_vehicles()]


def summary(results):
    return {
        "samples": SAMPLES,
        "seed": SEED,
        "headingSigmaDeg": model.HEADING_SIGMA_DEG,
        "scaleSigma": SCALE_SIGMA,
        "cellMissM": CELL_MISS_M,
        "maxRadiusM": MAX_RADIUS_M,
        "vehicles": [
            {
                "vehicle": item.vehicle,
                "worstRadius95M": round(item.worst_radius_95, 3),
                "worstMissProbability": round(item.worst_miss_probability, 4),
                "acceptable": item.acceptable,
                "cells": [
                    {
                        "cell": cell.cell,
                        "eastM": cell.east,
                        "northM": cell.north,
                        "sigmaEastM": round(cell.sigma_east, 3),
                        "sigmaNorthM": round(cell.sigma_north, 3),
                        "radius95M": round(cell.radius_95, 3),
                        "missProbability": round(cell.miss_probability, 4),
                    }
                    for cell in item.cells
                ],
            }
            for item in results
        ],
    }


if __name__ == "__main__":
    for result in measure_all():
        print(
            f"{result.vehicle}: en kötü %95 yarıçap {result.worst_radius_95:.3f} m, "
            f"hücre kaçırma olasılığı {result.worst_miss_probability:.4f}"
        )
