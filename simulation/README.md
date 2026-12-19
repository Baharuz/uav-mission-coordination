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

## Rescue Swarm worlds (task 2.3)

See [world setup and validation](worlds/README.md) for the open and obstacle maps.

## VIO pilot (task 2.5)

See [VIO pilot](vio/README.md) for the camera, OpenVINS and flight workflow and
[the validation record](../docs/validation/vio-pilot-2026-12-19.md) for its
accuracy against the simulator truth.
