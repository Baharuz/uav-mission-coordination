#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=23 GZ_PARTITION=rescue-vio-pilot GZ_IP=127.0.0.1

topics=$(gz topic -l)
printf '%s\n' "$topics" | grep -E 'x500_mono_cam_9.*(camera|imu)' || true
mapfile -t images < <(printf '%s\n' "$topics" | grep -E '/model/x500_mono_cam_9/.*sensor/camera/image$')
mapfile -t imus < <(printf '%s\n' "$topics" | grep -E '/model/x500_mono_cam_9/.*sensor/imu_sensor/imu$')
if [[ ${#images[@]} -ne 1 || ${#imus[@]} -ne 1 ]]; then
    echo 'Expected one camera image and primary IMU topic; sensor mapping needs inspection.'
    exit 1
fi
image_topic=${images[0]}
imu_topic=${imus[0]}
printf 'Camera: %s\nIMU: %s\n' "$image_topic" "$imu_topic"
exec ros2 run ros_gz_bridge parameter_bridge \
  "$image_topic@sensor_msgs/msg/Image[gz.msgs.Image" \
  "$imu_topic@sensor_msgs/msg/Imu[gz.msgs.IMU" \
  '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock' \
  --ros-args -r "$image_topic:=/vio/camera/image_raw" -r "$imu_topic:=/vio/imu"
