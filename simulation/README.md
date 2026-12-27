# Optional simulation examples

- `telemetry.sdf` is a direct Gazebo odometry demo separate from PX4 SITL.
  Start `gz sim -s -r simulation/telemetry.sdf` from the repository root.
  In a second terminal, use a disposable database and run
  `node --env-file-if-exists=.env gazebo-telemetry.js` from
  `services/telemetry-service`. Set `GAZEBO_DRONE_SERIAL` to a seeded serial.
  Run one telemetry writer per demo serial.
- `examples/gazebo-odometry.jsonl` is a sample of the same topic format.
- `python3 simulation/mission_handoff.py` runs the standalone battery
  handoff model. It simulates waypoint accounting and has no PX4 connection.
- See the [optional SITL grid guide](../docs/px4-sitl-sweep.md) for the
  actual three-instance flight demonstration.

- The [240-run experiment design](../docs/experiment-design.md) defines
  map geometry, difficulty inputs, paired seeds and the four configurations.
  Rebuild its planned-run matrix with `python3 simulation/experiments/generate_matrix.py`.
