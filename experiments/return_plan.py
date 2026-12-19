"""Task 3.5: common return of the three vehicles.

The vehicles finish their cells at different times. Instead of straggling home
one by one, the last vehicle triggers a single return event: everyone holds over
their last cell, then all three fly home together and land inside a short time
window. This module computes that plan and checks it against the battery
reserve.
"""
from dataclasses import dataclass

import mission_model as model

# All three must be on the ground within this many seconds of each other.
RETURN_WINDOW_S = 5.0
# Energy cost of hovering, as a share of the battery per second.
HOVER_PERCENT_PER_S = 100.0 / model.ENDURANCE_S


@dataclass(frozen=True)
class VehiclePlan:
    vehicle: str
    outbound_s: float
    home_s: float
    hold_s: float
    departure_s: float
    landing_s: float
    energy_percent: float
    remaining_percent: float
    home_cost_percent: float

    @property
    def reserve_kept(self):
        return self.remaining_percent - self.home_cost_percent >= model.RESERVE_PERCENT


@dataclass(frozen=True)
class ReturnPlan:
    trigger_s: float
    window_s: float
    vehicles: list

    @property
    def landing_spread_s(self):
        landings = [plan.landing_s for plan in self.vehicles]
        return max(landings) - min(landings)

    @property
    def within_window(self):
        return self.landing_spread_s <= self.window_s

    @property
    def all_landed(self):
        return all(plan.reserve_kept for plan in self.vehicles)


def outbound_time(vehicle):
    """Seconds from take-off to the last cell, including holds."""
    legs = model.route_legs(vehicle)[:-1]  # legs that end at the cells
    cruise = sum(model.distance(start, end) for start, end in legs) / model.CRUISE_SPEED_MPS
    return cruise + model.HOLD_PER_CELL_S * len(model.CELL_CENTRES[vehicle]) + model.TAKEOFF_S


def home_time(vehicle):
    last_cell = model.CELL_CENTRES[vehicle][-1]
    back = model.distance(last_cell, model.LAUNCH_ENU[vehicle])
    return back / model.CRUISE_SPEED_MPS + model.LANDING_S


def plan(vehicles=None):
    vehicles = vehicles or model.all_vehicles()
    trigger = max(outbound_time(vehicle) for vehicle in vehicles)
    plans = []
    for vehicle in vehicles:
        away = outbound_time(vehicle)
        home = home_time(vehicle)
        hold = trigger - away
        energy = (trigger + home) / model.ENDURANCE_S * 100.0
        plans.append(
            VehiclePlan(
                vehicle=vehicle,
                outbound_s=away,
                home_s=home,
                hold_s=hold,
                departure_s=trigger,
                landing_s=trigger + home,
                energy_percent=energy,
                remaining_percent=100.0 - energy,
                home_cost_percent=home * HOVER_PERCENT_PER_S,
            )
        )
    return ReturnPlan(trigger_s=trigger, window_s=RETURN_WINDOW_S, vehicles=plans)


def summary(result):
    return {
        "triggerS": round(result.trigger_s, 2),
        "windowS": result.window_s,
        "landingSpreadS": round(result.landing_spread_s, 2),
        "withinWindow": result.within_window,
        "allReservesKept": result.all_landed,
        "vehicles": [
            {
                "vehicle": item.vehicle,
                "outboundS": round(item.outbound_s, 2),
                "holdS": round(item.hold_s, 2),
                "departureS": round(item.departure_s, 2),
                "landingS": round(item.landing_s, 2),
                "energyPercent": round(item.energy_percent, 2),
                "remainingPercent": round(item.remaining_percent, 2),
                "homeCostPercent": round(item.home_cost_percent, 2),
                "reserveKept": item.reserve_kept,
            }
            for item in result.vehicles
        ],
    }


if __name__ == "__main__":
    plan_result = plan()
    print(f"Ortak dönüş tetiği: {plan_result.trigger_s:.1f} s")
    for item in plan_result.vehicles:
        print(
            f"{item.vehicle}: bekleme {item.hold_s:4.1f} s, iniş {item.landing_s:5.1f} s, "
            f"kalan batarya %{item.remaining_percent:5.2f}"
        )
    print(f"İniş yayılımı {plan_result.landing_spread_s:.2f} s (pencere {plan_result.window_s:.0f} s)")
