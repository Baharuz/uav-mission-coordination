#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
source "$HOME/openvins_ws/install/setup.bash"
export ROS_DOMAIN_ID=23
log=$(mktemp "$HOME/rescue-vio-estimator-XXXXXX.log")
printf 'OpenVINS kayıt dosyası: %s\n' "$log"
ros2 run ov_msckf run_subscribe_msckf --ros-args \
  -p config_path:="$HOME/openvins_ws/rescue-vio-config/estimator_config.yaml" 2>&1 | tee "$log"
