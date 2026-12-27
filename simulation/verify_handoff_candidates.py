"""Offline acceptance of candidate filtering for the recorded remaining cell.

Costs, durations, connection and position-health overrides are test inputs.
No vehicle command or assignment change is issued.
"""
import argparse
import csv
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from compare_energy_decisions import estimate_margin


@dataclass(frozen=True)
class Candidate:
    serial: str
    battery: Decimal
    connected: bool
    position_valid: bool
    measurement_age_seconds: float
    uncertainty: Decimal | None
    work_cost: Decimal
    return_cost: Decimal | None
    seconds_to_finish: int


MAX_UNCERTAINTY = Decimal("0.50")
MAX_MEASUREMENT_AGE_SECONDS = 6
DEADLINE_SECONDS = 30


def evaluate(candidate, now, deadline):
    margin = estimate_margin(candidate.uncertainty)
    remaining = candidate.battery - candidate.work_cost
    reserve = remaining - candidate.return_cost - margin if candidate.return_cost is not None and margin is not None else None
    finish = now + timedelta(seconds=candidate.seconds_to_finish)
    failures = []
    if not candidate.connected:
        failures.append("connection_unavailable")
    if not candidate.position_valid:
        failures.append("position_invalid")
    if not 0 <= candidate.measurement_age_seconds < MAX_MEASUREMENT_AGE_SECONDS:
        failures.append("position_stale")
    if candidate.uncertainty is None:
        failures.append("uncertainty_missing")
    elif candidate.uncertainty > MAX_UNCERTAINTY:
        failures.append("uncertainty_above_limit")
    if candidate.return_cost is None:
        failures.append("return_cost_missing")
    if reserve is not None and reserve < 0:
        failures.append("insufficient_energy")
    if finish > deadline:
        failures.append("deadline_exceeded")
    return finish, margin, reserve, failures


def run(telemetry_path, cell_path, output):
    with telemetry_path.open(newline="", encoding="utf-8") as handle:
        samples = {row["vehicle"]: row for row in csv.DictReader(handle) if row["version"] == "1"}
    with cell_path.open(newline="", encoding="utf-8") as handle:
        cells = list(csv.DictReader(handle))
    if len(cells) != 1 or cells[0]["disposition"] != "ready_for_transfer":
        raise ValueError("Expected one recorded remaining cell")
    cell = cells[0]
    now = datetime.fromisoformat(samples[cell["previous_owner"]]["decision_time"])
    deadline = now + timedelta(seconds=DEADLINE_SECONDS)
    candidates = [
        Candidate(
            serial, Decimal(row["battery_percent"]), True, True,
            (now - datetime.fromisoformat(row["measurement_timestamp"])).total_seconds(),
            Decimal(row["horizontal_uncertainty_m"]), Decimal("4"),
            Decimal("10"), 12
        )
        for serial, row in sorted(samples.items()) if serial != cell["previous_owner"]
    ]
    first, second = candidates
    cases = {
        "single_candidate": [first, replace(second, battery=Decimal("18"))],
        "equal_candidates": [first, replace(first, serial=second.serial)],
        "no_eligible_candidate": [
            replace(first, connected=False),
            replace(second, seconds_to_finish=31)
        ],
        "connection_lost": [replace(first, connected=False), second],
        "invalid_position": [replace(first, position_valid=False), second],
        "stale_position": [replace(first, measurement_age_seconds=6), second],
        "poor_position_quality": [replace(first, uncertainty=Decimal("0.51")), second],
        "return_cost_missing": [replace(first, return_cost=None), second],
        "insufficient_energy": [replace(first, return_cost=Decimal("95")), second],
        "deadline_equal": [replace(first, seconds_to_finish=30), replace(second, connected=False)],
        "deadline_exceeded": [replace(first, seconds_to_finish=31), second],
        "uncertainty_missing": [replace(first, uncertainty=None), second],
    }
    expected = {
        "single_candidate": "UAV-002", "equal_candidates": "UAV-002",
        "no_eligible_candidate": None, "connection_lost": "UAV-003",
        "invalid_position": "UAV-003", "stale_position": "UAV-003", "poor_position_quality": "UAV-003",
        "return_cost_missing": "UAV-003", "insufficient_energy": "UAV-003",
        "deadline_equal": "UAV-002", "deadline_exceeded": "UAV-003",
        "uncertainty_missing": "UAV-003",
    }

    rows = []
    for name, case in cases.items():
        evaluated = [(c, *evaluate(c, now, deadline)) for c in case]
        eligible = [item for item in evaluated if not item[-1]]
        # Earlier estimated finish, greater residual energy, stable serial as final tie-break.
        ranked = sorted(eligible, key=lambda item: (item[1], -item[3], item[0].serial))
        selected = ranked[0][0].serial if ranked else None
        assert selected == expected[name], (name, selected)
        if not ranked:
            reason = "no_eligible_candidate"
        elif len(ranked) == 1:
            reason = "only_eligible_candidate"
        elif (ranked[0][1], ranked[0][3]) == (ranked[1][1], ranked[1][3]):
            reason = "equal_estimates_serial_tiebreak"
        else:
            reason = "earliest_finish_then_energy_reserve"

        for candidate, finish, margin, reserve, failures in evaluated:
            rows.append({
                "scenario": name, "run_id": cell["run_id"], "cell_row": cell["cell_row"],
                "cell_column": cell["cell_column"], "previous_owner": cell["previous_owner"],
                "candidate": candidate.serial, "decision_time": now.isoformat(),
                "source_measurement_timestamp": samples[candidate.serial]["measurement_timestamp"],
                "battery_pct": candidate.battery, "connected": candidate.connected,
                "position_valid": candidate.position_valid, "measurement_age_seconds": candidate.measurement_age_seconds,
                "uncertainty_m": candidate.uncertainty,
                "work_cost_pp": candidate.work_cost, "return_cost_pp": candidate.return_cost,
                "safety_margin_pp": margin, "energy_surplus_pp": reserve,
                "estimated_finish": finish.isoformat(), "deadline": deadline.isoformat(),
                "eligible": not failures, "rejection_reasons": "|".join(failures),
                "selected": selected, "selection_reason": reason,
            })
        print(name, selected or "none", reason)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--telemetry", type=Path, required=True)
    parser.add_argument("--cell", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.telemetry, args.cell, args.output)
