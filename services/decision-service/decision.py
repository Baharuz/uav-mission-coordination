"""Decision logic for partial work, successor selection and versioned authority.

The service answers one question: when the vehicle that owns a mission cannot
continue, which other vehicle takes the remaining cells, and under which
authority version? The rules are kept here so they can be tested without HTTP.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

# A vehicle that falls below this battery level is never a successor.
MIN_BATTERY_PERCENT = 30.0
# Reserve kept for the flight home when a candidate is evaluated.
RETURN_RESERVE_PERCENT = 12.0
# Ground uncertainty above this makes the position unusable for a handoff.
MAX_UNCERTAINTY_M = 1.0
# Rough costs used to decide whether a successor can finish the remaining work.
ENERGY_PERCENT_PER_METRE = 0.55
HOVER_PERCENT_PER_CELL = 1.5
CELL_TRAVEL_M = 4.0
# How long the new owner may act before the authority expires.
LEASE_SECONDS = 90


class DecisionError(ValueError):
    """A request that the service refuses to answer."""


class VersionConflict(DecisionError):
    """The caller tried to reuse or skip an authority version."""


@dataclass(frozen=True)
class Vehicle:
    name: str
    battery_percent: float
    uncertainty_m: float
    distance_to_next_cell_m: float
    distance_home_m: float

    def energy_needed(self, remaining_cells: int) -> float:
        """Battery percentage needed to reach the remaining cells and fly home."""
        if remaining_cells <= 0:
            return self.distance_home_m * ENERGY_PERCENT_PER_METRE
        travel = self.distance_to_next_cell_m + CELL_TRAVEL_M * (remaining_cells - 1)
        return (
            (travel + self.distance_home_m) * ENERGY_PERCENT_PER_METRE
            + HOVER_PERCENT_PER_CELL * remaining_cells
        )

    def margin(self, remaining_cells: int) -> float:
        """Battery left above the return reserve; negative means not feasible."""
        return self.battery_percent - self.energy_needed(remaining_cells) - RETURN_RESERVE_PERCENT


@dataclass(frozen=True)
class Progress:
    """Mission progress: which cells exist and who has visited which one."""
    mission_id: str
    cells: tuple[str, ...]
    visited: dict[str, str] = field(default_factory=dict)

    def remaining_cells(self) -> list[str]:
        return [cell for cell in self.cells if cell not in self.visited]

    def visited_by(self, vehicle: str) -> list[str]:
        return [cell for cell, owner in self.visited.items() if owner == vehicle]


@dataclass(frozen=True)
class Authority:
    """Versioned right to act as the mission owner."""
    mission_id: str
    version: int
    holder: str
    granted_at: datetime
    lease_expires_at: datetime

    def expired(self, now: datetime) -> bool:
        return now >= self.lease_expires_at


@dataclass(frozen=True)
class Decision:
    outcome: str
    progress: Progress
    remaining: list[str]
    successor: Vehicle | None
    authority: Authority | None
    reason: str | None = None

    def as_dict(self) -> dict:
        return {
            "outcome": self.outcome,
            "missionId": self.progress.mission_id,
            "completedCells": [cell for cell in self.progress.cells if cell in self.progress.visited],
            "remainingCells": self.remaining,
            "successor": None if self.successor is None else self.successor.name,
            "authority": None if self.authority is None else {
                "version": self.authority.version,
                "holder": self.authority.holder,
                "grantedAt": self.authority.granted_at.isoformat(),
                "leaseExpiresAt": self.authority.lease_expires_at.isoformat(),
            },
            "reason": self.reason,
        }


def extract_partial_work(progress: Progress, failing_vehicle: str) -> list[str]:
    """Return what is still owed after the failing vehicle drops out.

    A cell counts as done only when the progress map says it was visited, so
    cells the failing vehicle claimed but never reached stay in the list and the
    successor inherits the incomplete work instead of restarting it.
    """
    return progress.remaining_cells()


def candidate_vehicles(vehicles, failing_vehicle: str, remaining_cells: int):
    """Vehicles that may take over, most capable first.

    A candidate must be another vehicle, have a usable position, keep a battery
    margin above the return reserve, and stay above the minimum battery level.
    """
    scored = []
    for vehicle in vehicles:
        if vehicle.name == failing_vehicle:
            continue
        if vehicle.uncertainty_m > MAX_UNCERTAINTY_M:
            continue
        if vehicle.battery_percent < MIN_BATTERY_PERCENT:
            continue
        margin = vehicle.margin(remaining_cells)
        if margin <= 0:
            continue
        scored.append((margin, -vehicle.distance_to_next_cell_m, vehicle))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored]


def grant_authority(mission_id: str, current_version: int, holder: str, now: datetime) -> Authority:
    """Issue the next authority version, with a bounded lease."""
    if current_version < 0:
        raise VersionConflict("authority version cannot be negative")
    return Authority(
        mission_id=mission_id,
        version=current_version + 1,
        holder=holder,
        granted_at=now,
        lease_expires_at=now + timedelta(seconds=LEASE_SECONDS),
    )


def decide(progress: Progress, failing_vehicle: str, vehicles, current_version: int, now: datetime) -> Decision:
    """Full handoff decision: partial work, successor, authority version."""
    if failing_vehicle not in {vehicle.name for vehicle in vehicles}:
        raise DecisionError(f"unknown vehicle: {failing_vehicle}")
    remaining = extract_partial_work(progress, failing_vehicle)
    if not remaining:
        return Decision("complete", progress, [], None, None, "no remaining cells")

    candidates = candidate_vehicles(vehicles, failing_vehicle, len(remaining))
    if not candidates:
        # No vehicle can finish the work: the mission must stop and be reported.
        return Decision("timeout", progress, remaining, None, None, "no feasible successor")

    successor = candidates[0]
    authority = grant_authority(progress.mission_id, current_version, successor.name, now)
    return Decision("handoff", progress, remaining, successor, authority)
