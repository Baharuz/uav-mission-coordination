"""Compare two illustrative decision rules offline on the same recorded telemetry.

All energy quantities are battery percentage points. The route-cost scenarios
and uncertainty multiplier are experimental inputs, not calibrated PX4 values.
"""
import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from mission_handoff import LOW_BATTERY_THRESHOLD


FIXED_THRESHOLD = Decimal(LOW_BATTERY_THRESHOLD)
BASE_RESERVE = Decimal("5")
UNCERTAINTY_WEIGHT = Decimal("10")
PRECISION = Decimal("0.01")
ROUTES = {"short": Decimal("10"), "long": Decimal("16")}


def estimate_margin(uncertainty):
    if uncertainty is None:
        return None
    return (BASE_RESERVE + UNCERTAINTY_WEIGHT * uncertainty).quantize(
        PRECISION, rounding=ROUND_HALF_UP)


def compare(telemetry, scenario, battery, route, uncertainty):
    cost = ROUTES[route]
    margin = estimate_margin(uncertainty)
    threshold = cost + margin if margin is not None else None
    common = {
        "run_id": telemetry["run_id"],
        "vehicle": telemetry["vehicle"],
        "measurement_timestamp": telemetry["measurement_timestamp"],
        "north_m": telemetry["north_m"],
        "east_m": telemetry["east_m"],
        "down_m": telemetry["down_m"],
        "source_battery_pct": telemetry["battery_percent"],
        "scenario": scenario,
        "route": route,
        "battery_pct": battery,
        "uncertainty_m": uncertainty,
        "return_cost_pp": cost,
    }
    fixed_leaves = battery < FIXED_THRESHOLD
    yield {
        **common, "method": "fixed_20",
        "threshold_pct": FIXED_THRESHOLD, "safety_margin_pp": None,
        "decision": "leave" if fixed_leaves else "continue",
        "reason": "battery_below_20" if fixed_leaves else "battery_at_or_above_20",
    }
    if threshold is None:
        yield {
            **common, "method": "route_uncertainty", "threshold_pct": None,
            "safety_margin_pp": None, "decision": "not_evaluated",
            "reason": "uncertainty_missing",
        }
        return
    leaves = battery < threshold
    yield {
        **common, "method": "route_uncertainty",
        "threshold_pct": threshold, "safety_margin_pp": margin,
        "decision": "leave" if leaves else "continue",
        "reason": "battery_below_return_plus_margin" if leaves else "battery_at_or_above_return_plus_margin",
    }


def run(source, output):
    with source.open(newline="", encoding="utf-8") as handle:
        telemetry = [row for row in csv.DictReader(handle) if row["version"] == "1"]
    if len(telemetry) != 3 or len({row["vehicle"] for row in telemetry}) != 3:
        raise ValueError("Expected three different recorded vehicles")
    rows = []
    for sample in telemetry:
        uncertainty = Decimal(sample["horizontal_uncertainty_m"])
        for route, cost in ROUTES.items():
            original_battery = Decimal(sample["battery_percent"])
            threshold = cost + estimate_margin(uncertainty)
            cases = [
                ("recorded", original_battery),
                ("fixed_below", Decimal("19.99")),
                ("fixed_equal", Decimal("20")),
                ("fixed_above", Decimal("20.01")),
                ("route_below", threshold - PRECISION),
                ("route_equal", threshold),
                ("route_above", threshold + PRECISION),
            ]
            for scenario, battery in cases:
                rows.extend(compare(sample, scenario, battery, route, uncertainty))
        rows.extend(compare(sample, "uncertainty_missing", Decimal("20"), "short", None))

    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.source, args.output)
    print(f"{len(result)} decisions written")
