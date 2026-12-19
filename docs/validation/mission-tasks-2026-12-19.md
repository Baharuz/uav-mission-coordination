# Rescue Swarm task record, 19 December 2026

Fifteen tasks from the shared plan are complete on branch
`feat/rescue-swarm-tasks`. Three were finished earlier (`2a41189`, `5b9990c`);
the rest landed today. Every claim below has a file or a console record next to
it. The campaign that produces 120–240 main runs (`6.1`) and the metrics report
that depends on it (`6.3`) are the only tasks still open.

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
| 4.5 | Two-of-three vehicle scenarios | 13 checks covering one candidate, equal candidates, no candidate and timeout, [record](verify-2of3-2026-12-19.json) |
| 5.1 | Four runs from the same start | 4 flights, start spread 0.0183 m, [campaign](pilot-campaign-2026-12-19.txt) |
| 5.2 | Reset with the same seed | Reset script plus 1187 identical parameters across four runs |
| 5.4 | Dated pilot parameter file | [1187 parameters](pilot-params-2026-12-19.json) captured before each flight |
| 6.2 | Stress and misuse checks | 11 checks: 25 racing callers, broken bodies, 413 for oversized bodies, [record](stress-2026-12-19.json) |

A Turkish, plain-language walkthrough of the first ten tasks is in
[the task report PDF](../reports/Rescue_Swarm_10_Gorev_Raporu_2026-12-19.pdf),
regenerated with `docs/reports/make-report-pdf.py` (needs `reportlab`).

## Repeatable pilot campaign (5.1, 5.2, 5.4)

`simulation/vio/pilot-campaign.sh` resets the machine, starts the world with seed
42, captures the parameter list, flies the same square and repeats. Four accepted
runs:

| Run | Start N/E/D (m) | Duration (s) | Path (m) | VIO ATE RMSE (m) |
|---|---|---:|---:|---:|
| `jVK8Ct` | -0.0025 / 0.0122 / -1.3889 | 30.12 | 16.18 | 0.198 |
| `HpNUUe` | 0.0044 / 0.0246 / -1.3884 | 30.09 | 16.17 | 0.101 |
| `HX5pzf` | 0.0033 / 0.0253 / -1.4003 | 30.18 | 16.28 | 0.043 |
| `9m2ZGu` | 0.0046 / 0.0236 / -1.3888 | 30.19 | 16.33 | 0.028 |

Start spread 0.0183 m (limit 0.05), duration spread 0.10 s (limit 2.0), path
spread 0.16 m (limit 0.5). The four parameter files hold 1187 parameters each
with **zero differences**, so the settings are genuinely the same run to run.
Full record: [campaign summary](pilot-campaign-2026-12-19.txt),
[campaign JSON](pilot-campaign-2026-12-19.json).

Two failures were kept rather than hidden. An earlier campaign produced one run
whose VIO solution diverged (ATE 407 m) and one run where the estimator had
already stopped before the pilot started; both were rejected and retried. The
ATE spread above (0.028–0.198 m) says the estimator's early transient, not its
steady tracking, is what varies between runs: the best run has a median error of
7 mm and the worst has a single 0.75 m excursion at initialisation.

## Two-of-three handoff (4.5)

`services/decision-service/verify-2of3.py` drives the HTTP service through the
candidate cases the plan asks for: exactly one candidate, two candidates with
equal margin (the closer cell wins, twice in a row), no candidate (timeout, no
owner, no version increase) and the stale-version conflict that prevents two
owners. 13 of 13 checks pass.

## Stress and misuse (6.2)

`services/decision-service/stress.py`: 25 simultaneous callers race for the same
mission and exactly one handoff is accepted (24 conflicts, one version). p95
latency is 0.7 ms on this machine. Invalid JSON, missing fields, negative battery
and negative uncertainty are refused with 400; a body above 1 MB gets 413; a
200-cell mission is answered in 1.2 ms; an empty remaining list returns
`complete`. 11 of 11 checks pass.

Two guards were added to the service because of these tests: the body limit and
the value range check.

## Still open

`6.1` (120–240 main runs, or a justified lower number) and `6.3` (the metrics
report that depends on those runs). Nothing else is claimed.

## Method notes

- The energy and uncertainty modules are geometric models driven by the Stage B
  geometry. They are not flight measurements, and their parameters (1.2 m/s,
  210 s endurance, 8 s per-cell hold) are stated in
  [`experiments/README.md`](../../experiments/README.md) so the numbers can be
  recomputed or challenged.
- The decision service is standard-library only and keeps its authority versions
  in memory. Durable handoff history stays in PostgreSQL through
  `POST /api/missions/:id/handoffs`.
- The campaign measures one vehicle in an obstacle-free world. It says nothing
  yet about the easy, medium and dense worlds of task 2.4.
- Every verification script exits non-zero on a failed check, so they can run in
  CI unchanged.
