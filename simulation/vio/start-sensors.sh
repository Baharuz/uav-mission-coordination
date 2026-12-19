#!/usr/bin/env bash
set -eo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
export PX4_PACKAGE="${PX4_PACKAGE:-/opt/px4-gazebo}"
export GZ_PARTITION=rescue-vio-pilot GZ_IP=127.0.0.1
export ROS_DOMAIN_ID=23
# Gazebo Harmonic is installed outside ROS. The ROS vendor CLI does not
# provide gz sim on this installation.
export PATH="/usr/bin:$PATH"
unset GZ_CONFIG_PATH
export GZ_SIM_RESOURCE_PATH="$PX4_PACKAGE/share/gz/models:$PX4_PACKAGE/share/gz/worlds"
export GZ_SIM_SERVER_CONFIG_PATH="$PX4_PACKAGE/share/gz/server.config"
export GZ_SIM_SYSTEM_PLUGIN_PATH="$PX4_PACKAGE/lib/gz/plugins"

run_dir=$(mktemp -d "$HOME/rescue-vio-pilot-XXXXXX")
printf 'VIO pilot kayıt dizini: %s\n' "$run_dir"
printf 'Gazebo bölümü: %s\n' "$GZ_PARTITION"
export XDG_DATA_HOME="$run_dir/data"
mkdir -p "$run_dir/vehicle"
gz sim -r --seed 42 "$repo/simulation/vio/rescue_vio_pilot.sdf" > "$run_dir/gazebo.log" 2>&1 &
gazebo_pid=$!
px4_pid=
cleanup() {
  if [[ -n "$px4_pid" ]]; then kill -TERM "$px4_pid" 2>/dev/null || true; fi
  kill -TERM "$gazebo_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

for attempt in {1..30}; do
  if gz service -l | grep -Fxq '/world/default/create'; then break; fi
  if ! kill -0 "$gazebo_pid" 2>/dev/null; then
    tail -n 20 "$run_dir/gazebo.log"
    exit 1
  fi
  sleep 1
done
if ! gz service -l | grep -Fxq '/world/default/create'; then
  echo 'Gazebo world creation service unavailable.'
  exit 1
fi

(
  cd "$run_dir/vehicle"
  ln -s "$PX4_PACKAGE/etc" etc
  export PX4_GZ_STANDALONE=1 PX4_SYS_AUTOSTART=4010
  export PX4_SIM_MODEL=gz_x500_mono_cam PX4_GZ_WORLD=default
  export PX4_GZ_MODEL_POSE=0,0,0,0,0,0 PX4_PARAM_MAV_SYS_ID=1
  export PX4_PARAM_EKF2_GPS_CTRL=0 PX4_PARAM_COM_RC_IN_MODE=4
  export PX4_PARAM_EKF2_EV_CTRL=3 PX4_PARAM_EKF2_HGT_REF=3 PX4_PARAM_EKF2_EV_NOISE_MD=0
  exec "$PX4_PACKAGE/bin/px4" -i 9 -d
) > "$run_dir/px4.log" 2>&1 &
px4_pid=$!
printf 'Kameralı yerel SITL başlatılıyor. Kalkış komutu gönderilmiyor.\n'
wait "$px4_pid"
