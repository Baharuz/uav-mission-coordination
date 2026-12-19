#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=23 GZ_PARTITION=rescue-vio-pilot GZ_IP=127.0.0.1
# Gazebo Harmonic lives outside ROS. ROS vendor libraries shadow the system
# gz-transport build, so the Gazebo CLI must run without the ROS library paths.
gz_clean() { env -u LD_LIBRARY_PATH -u PYTHONPATH /usr/bin/gz "$@"; }

# PX4 spawns the camera model a few seconds after the world starts; wait for it
# instead of failing on the first listing.
images=()
imus=()
for attempt in {1..60}; do
    topics=$(gz_clean topic -l)
    mapfile -t images < <(printf '%s\n' "$topics" | grep -E '/model/x500_mono_cam_9/.*sensor/camera/image$')
    mapfile -t imus < <(printf '%s\n' "$topics" | grep -E '/model/x500_mono_cam_9/.*sensor/imu_sensor/imu$')
    if [[ ${#images[@]} -eq 1 && ${#imus[@]} -eq 1 ]]; then break; fi
    if (( attempt == 60 )); then
        printf '%s\n' "$topics" | grep -E 'x500_mono_cam_9.*(camera|imu)' || true
        echo 'Expected one camera image and primary IMU topic; sensor mapping needs inspection.'
        exit 1
    fi
    sleep 1
done
image_topic=${images[0]}
imu_topic=${imus[0]}
printf 'Camera: %s\nIMU: %s\n' "$image_topic" "$imu_topic"
exec ros2 run ros_gz_bridge parameter_bridge \
  "$image_topic@sensor_msgs/msg/Image[gz.msgs.Image" \
  "$imu_topic@sensor_msgs/msg/Imu[gz.msgs.IMU" \
  '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock' \
  --ros-args -r "$image_topic:=/vio/camera/image_raw" -r "$imu_topic:=/vio/imu"
