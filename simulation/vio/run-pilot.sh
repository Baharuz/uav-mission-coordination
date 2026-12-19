#!/usr/bin/env bash
set -eo pipefail
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=23 GZ_PARTITION=rescue-vio-pilot GZ_IP=127.0.0.1
export PYTHONUNBUFFERED=1
if ! ros2 node list --no-daemon | grep -q 'run_subscribe_msckf'; then
  echo 'OpenVINS is not running. Start the estimator before the pilot.'
  exit 1
fi
run_dir=$(mktemp -d "$HOME/rescue-vio-flight-XXXXXX")
printf 'VIO uçuş kayıtları: %s\n' "$run_dir"
export PATH="/usr/bin:$PATH"
unset GZ_CONFIG_PATH
# ROS vendor libraries shadow the system gz-transport build (see start-sensors.sh).
gz_clean() { env -u LD_LIBRARY_PATH -u PYTHONPATH /usr/bin/gz "$@"; }
pids=()
cleanup() {
  if (( ${#pids[@]} > 1 )); then kill -INT "${pids[1]}" 2>/dev/null || true; fi
  if (( ${#pids[@]} > 0 )); then kill -TERM "${pids[0]}" 2>/dev/null || true; fi
  for attempt in {1..10}; do
    if (( ${#pids[@]} < 2 )) || ! kill -0 "${pids[1]}" 2>/dev/null; then break; fi
    sleep 1
  done
  for pid in "${pids[@]}"; do kill -TERM "$pid" 2>/dev/null || true; done
  for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
timeout 5 env -u LD_LIBRARY_PATH -u PYTHONPATH /usr/bin/gz topic -e -n 1 -t /world/default/model/x500_mono_cam_9/link/camera_link/sensor/camera/camera_info > "$run_dir/camera-info.txt"
gz_clean topic -e --json-output -t /world/default/pose/info > "$run_dir/gazebo-poses.jsonl" &
pids+=("$!")
ros2 bag record -o "$run_dir/odometry" --topics /poseimu /odomimu /vio/imu /clock > "$run_dir/rosbag.log" 2>&1 &
pids+=("$!")
sleep 3
for pid in "${pids[@]}"; do kill -0 "$pid"; done
"$HOME/atlas-ekf2-test/venv/bin/python" "$repo/simulation/vio/pilot-flight.py" "$run_dir/flight.csv" | tee "$run_dir/flight.log"
sleep 2
