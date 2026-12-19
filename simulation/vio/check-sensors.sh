#!/usr/bin/env bash
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=23 GZ_PARTITION=rescue-vio-pilot GZ_IP=127.0.0.1
printf '\n--- ROS topics ---\n'
ros2 topic list -t --no-daemon
for topic in /vio/camera/image_raw /vio/imu; do
  printf '\n--- %s ---\n' "$topic"
  ros2 topic info "$topic" --verbose
done
printf '\n--- Gazebo topics ---\n'
env -u GZ_CONFIG_PATH /usr/bin/gz topic -l | grep -E 'x500_mono_cam_9|^/clock$'
printf '\n--- Gazebo IMU messages ---\n'
timeout 5 env -u GZ_CONFIG_PATH /usr/bin/gz topic -e -n 1 -t /world/default/model/x500_mono_cam_9/link/base_link/sensor/imu_sensor/imu
