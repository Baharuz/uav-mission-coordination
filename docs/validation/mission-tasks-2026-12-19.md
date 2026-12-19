# Rescue Swarm task record, 19 December 2026

Ten tasks from the shared plan are complete on branch `feat/rescue-swarm-tasks`.
Three were finished earlier (`2a41189`, `5b9990c`); the rest landed in this
round. Every claim below has a file or a console record next to it.

| Task | What it delivers | Evidence |
|---|---|---|
| 2.3 | Open and obstacle maps | [`rescue_open.sdf`](../../simulation/worlds/rescue_open.sdf), [`rescue_obstacles.sdf`](../../simulation/worlds/rescue_obstacles.sdf), [world notes](../../simulation/worlds/README.md) |
| 2.4 | Easy, medium and hard difficulty sets | [`difficulty.json`](../../simulation/worlds/difficulty.json), occupancy 3.82% / 11.12% / 15.18% |
| 2.5 | VIO pilot and accuracy report | [VIO pilot record](vio-pilot-2026-12-19.md), 0.039 m ATE RMSE |
| 3.1 | Fourth Python service (`decision-service`) | [`services/decision-service`](../../services/decision-service/README.md), [24 checks](decision-service-2026-12-19.txt) |
| 3.3 | Battery share per vehicle | 20.99 / 21.47 / 18.93 against the planned 21 / 20 / 19, [measurements](mission-tasks-2026-12-19.csv) |
| 3.4 | Route uncertainty method | 2000 seeded samples, worst 95% radius 0.917 m, [record](mission-tasks-2026-12-19.txt) |
| 3.5 | Common return event | One trigger at 30.65 s, landings inside 3.13 s, reserves kept |
| 4.1 | Partial work extraction | Unvisited cells stay owed after the owner drops out |
| 4.2 | Successor selection | Battery margin, position quality and return cost decide the new owner |
| 4.3 | Versioned authority | Version per handoff, 90 s lease, stale version returns 409 |

A Turkish, plain-language walkthrough of these ten tasks is in
[the task report PDF](../reports/Rescue_Swarm_10_Gorev_Raporu_2026-12-19.pdf),
regenerated with `docs/reports/make-report-pdf.py` (needs `reportlab`).

Full numbers, including the geometry and every check, are in
[`mission-tasks-2026-12-19.json`](mission-tasks-2026-12-19.json) and
[`decision-service-2026-12-19.json`](decision-service-2026-12-19.json).

## Still open

`4.5` (dedicated two-of-three vehicle run), `5.1`, `5.2`, `5.4`, `6.1`, `6.2`
and `6.3` are not claimed here. The decision service already exercises a
two-vehicle case in its tests, but no measured three-vehicle handoff flight has
been flown for 4.5.

## Method notes

- The energy and uncertainty modules are geometric models driven by the Stage B
  geometry. They are not flight measurements, and their parameters (1.2 m/s,
  210 s endurance, 8 s per-cell hold) are stated in
  [`experiments/README.md`](../../experiments/README.md) so the numbers can be
  recomputed or challenged.
- The decision service is standard-library only and keeps its authority
  versions in memory. Durable handoff history stays in PostgreSQL through
  `POST /api/missions/:id/handoffs`.
- Both verification scripts exit non-zero on any failed check, so they can run in
  CI unchanged.
