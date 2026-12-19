# VIO pilot (task 2.5)

One simulated x500 with a mono camera flies a short local trajectory while
OpenVINS runs on the Gazebo camera and IMU streams. The estimator output is
recorded and compared with the simulator truth afterwards; VIO does not command
the vehicle in this workflow.

All scripts use Gazebo partition `rescue-vio-pilot` and ROS domain 23, so they
do not disturb other SITL runs.

## Order

```bash
# terminal 1: Gazebo world and PX4 instance 9 (start outside a sourced ROS shell)
simulation/vio/start-sensors.sh

# terminal 2: camera and IMU bridge to /vio/camera/image_raw and /vio/imu
simulation/vio/bridge-sensors.sh

# terminal 3: calibration files and the estimator
python3 simulation/vio/prepare-openvins.py   # once, writes ~/openvins_ws/rescue-vio-config
simulation/vio/start-estimator.sh

# terminal 4: 2 m take-off, closed square, landing
simulation/vio/run-pilot.sh

# afterwards: compare /poseimu with the Gazebo truth
python3 simulation/vio/analyze-flight.py ~/rescue-vio-flight-XXXXXX
```

## Repeatable campaign (tasks 5.1, 5.2, 5.4)

`pilot-campaign.sh` repeats the flight from a known state: it stops leftover
processes, clears the Gazebo state, starts the same world with seed 42, records
the full PX4 parameter list, flies, and compares the runs afterwards.

```bash
RUNS=4 simulation/vio/pilot-campaign.sh      # ~2.5 min per run
simulation/vio/reset-sitl.sh --check         # leftovers before a run
simulation/vio/sitl-params.py --port 14549 --out params.json
simulation/vio/compare-runs.py ~/rescue-vio-flight-A ~/rescue-vio-flight-B
```

A run counts only when the pilot landed and the estimator was alive. The VIO
comparison is made after the campaign, on complete recordings: the pose recorder
is still flushing when the pilot returns, and judging a run mid-flight gave
optimistic numbers in an earlier attempt.

`check-sensors.sh` prints the ROS topics, the Gazebo topics and one raw IMU
message when a stream is missing.

## Gazebo and ROS libraries

Gazebo Harmonic is installed outside ROS. `/opt/ros/jazzy` prepends its vendor
libraries, which shadow the system `gz-transport` build and break the Gazebo CLI
with an undefined symbol. Start `start-sensors.sh` from a shell that has not
sourced ROS, and let `bridge-sensors.sh`, `check-sensors.sh` and `run-pilot.sh`
strip the ROS library paths for their `gz` calls. They already do this.

## Results

The current accuracy record, including the run identifiers and the fixes made
to the bridge, is in
[the VIO pilot validation](../docs/validation/vio-pilot-2026-12-19.md).
