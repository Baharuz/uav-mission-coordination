# Decision service (tasks 3.1, 4.1, 4.2, 4.3)

The fourth Python service in the architecture, alongside `fleet-soap` and
`telemetry-queue`. It answers the handoff question: when the vehicle that owns a
mission cannot continue, who takes the remaining cells, and under which
authority version?

It uses only the standard library, so it starts without `pip install`.

```bash
cd services/decision-service
python3 server.py                  # http://127.0.0.1:3011
python3 verify.py                  # 24 checks, logic and HTTP
```

Environment variables: `DECISION_API_KEY` (default `local-dev-key`, sent as
`x-api-key`) and `DECISION_PORT` (default 3011).

## Endpoints

`GET /health` — liveness, no key required.

`POST /decide` — operator key required. Request:

```json
{
  "missionId": "mission-3",
  "cells": ["c1", "c2", "c3", "c4", "c5", "c6"],
  "visited": {"c1": "UAV-001", "c2": "UAV-001"},
  "failingVehicle": "UAV-001",
  "vehicles": [
    {"name": "UAV-001", "batteryPercent": 58, "uncertaintyM": 0.21,
     "distanceToNextCellM": 1.0, "distanceHomeM": 9.6}
  ],
  "currentVersion": 0
}
```

Response: `outcome` (`handoff`, `timeout` or `complete`), `completedCells`,
`remainingCells`, `successor`, `authority` (version, holder, granted and lease
times) and `reason`.

## Rules

- **Partial work (4.1).** A cell counts as done only when the progress map says
  it was visited. Cells the failing vehicle claimed but never reached stay in
  the remaining list, so the successor continues the mission instead of
  restarting it.
- **Successor selection (4.2).** Candidates are other vehicles with a usable
  position (uncertainty at most 1.0 m), a battery above 30%, and a positive
  margin after paying for the remaining cells plus the flight home and the 12%
  reserve. The best margin wins; distance to the next cell breaks ties.
- **Versioned authority (4.3).** Every accepted handoff issues the next version
  with a 90-second lease. Reusing or skipping a version is a conflict (409), so
  two vehicles cannot hold the same mission at the same time.
- **Timeout.** When no candidate is feasible the answer is `timeout` with
  `reason`, never a silent handoff to an unsuitable vehicle.

The service keeps versions in memory; the durable record stays in
`mission_handoff_history` through the API gateway endpoint documented in
[run observations](../../docs/run-observations.md).
