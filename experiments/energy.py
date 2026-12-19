"""Task 3.3: energy spent by each vehicle on the six-cell survey mission.

The model turns the route geometry into flight time and then into a battery
share. It is deliberately simple: cruise at a fixed speed, hover over each
cell, take off and land once. The result is compared with the shares the shared
plan expects (21, 20 and 19 percent).
"""
from dataclasses import dataclass

import mission_model as model


@dataclass(frozen=True)
class EnergyResult:
    vehicle: str
    route_m: float
    flight_s: float
    percent: float
    remaining_percent: float
    target_percent: float
    deviation_percent: float

    @property
    def within_tolerance(self):
        return abs(self.deviation_percent) <= model.ENERGY_TOLERANCE_PERCENT


def measure(vehicle):
    route = model.route_length(vehicle)
    flight = model.route_time(vehicle)
    percent = model.energy_percent(vehicle)
    target = model.TARGET_ENERGY_PERCENT[vehicle]
    return EnergyResult(
        vehicle=vehicle,
        route_m=route,
        flight_s=flight,
        percent=percent,
        remaining_percent=100.0 - percent,
        target_percent=target,
        deviation_percent=percent - target,
    )


def measure_all():
    return [measure(vehicle) for vehicle in model.all_vehicles()]


def summary(results):
    return {
        "model": {
            "cruiseSpeedMps": model.CRUISE_SPEED_MPS,
            "enduranceS": model.ENDURANCE_S,
            "holdPerCellS": model.HOLD_PER_CELL_S,
            "takeoffS": model.TAKEOFF_S,
            "landingS": model.LANDING_S,
            "reservePercent": model.RESERVE_PERCENT,
        },
        "tolerancePercent": model.ENERGY_TOLERANCE_PERCENT,
        "vehicles": [
            {
                "vehicle": item.vehicle,
                "routeM": round(item.route_m, 2),
                "flightS": round(item.flight_s, 2),
                "energyPercent": round(item.percent, 2),
                "remainingPercent": round(item.remaining_percent, 2),
                "targetPercent": item.target_percent,
                "deviationPercent": round(item.deviation_percent, 2),
                "withinTolerance": item.within_tolerance,
            }
            for item in results
        ],
    }


if __name__ == "__main__":
    for result in measure_all():
        print(
            f"{result.vehicle}: rota {result.route_m:5.2f} m, uçuş {result.flight_s:5.1f} s, "
            f"batarya %{result.percent:5.2f} (hedef %{result.target_percent:.0f}, "
            f"sapma {result.deviation_percent:+.2f})"
        )
