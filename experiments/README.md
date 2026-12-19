# Mission experiments (tasks 3.3, 3.4, 3.5)

Small, deterministic models of the six-cell survey mission: how much battery
each vehicle spends (3.3), how far its position can drift (3.4) and how the
three vehicles return together (3.5). No simulator is needed; the geometry comes
from the Stage B mission recorded in
[`simulation/worlds/difficulty.json`](../simulation/worlds/difficulty.json).

```bash
cd experiments
python3 energy.py        # battery share per vehicle
python3 uncertainty.py   # 2000 sampled routes, fixed seed
python3 return_plan.py   # common return schedule
python3 verify.py --json ../docs/validation/mission-tasks-2026-12-19.json \
                  --csv  ../docs/validation/mission-tasks-2026-12-19.csv
```

## Geometry and constants

Launch points are ENU (0,0), (8,0) and (0,8). The survey area is east 0–6,
north 5–14 with 3 m cells: UAV-001 flies the west column, UAV-002 the east
column, UAV-003 the top row. Cruise is 1.2 m/s, a full battery lasts 210 s, each
cell is held for 8 s, take-off and landing take 6 s each, and 12% of the battery
is kept as a reserve.

## Results

| Task | Measurement | Value |
|---|---|---|
| 3.3 | Battery share, UAV-001 / 002 / 003 | 20.99% / 21.47% / 18.93% (plan: 21 / 20 / 19) |
| 3.3 | Route length, UAV-001 / 002 / 003 | 19.29 / 20.51 / 14.11 m |
| 3.4 | Worst 95% position radius | 0.881 / 0.917 / 0.756 m |
| 3.4 | Cell miss probability | 0.0000 for all cells |
| 3.5 | Common return trigger | 30.65 s after take-off |
| 3.5 | Landing spread | 3.13 s (window 5 s) |
| 3.5 | Battery left after landing | 78.73% / 78.53% / 80.02% |

The energy model lands within 1.5 percentage points of the plan's 21/20/19 for
every vehicle, which is inside the 2-point tolerance the checks use. UAV-002 is
the outlier because its launch point is the farthest from its cells.

## Limits

These are geometric models, not flight measurements. Wind, controller effort,
sensor degradation and battery ageing are not modelled, and the uncertainty run
assumes independent legs. The values are useful for planning and for comparing
scenarios; the SITL and VIO records remain the source of measured flight data.
