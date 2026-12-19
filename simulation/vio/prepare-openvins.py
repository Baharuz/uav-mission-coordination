"""Generate camera/IMU calibration and estimator settings for the simulated x500."""
import math
from pathlib import Path
import re

source = Path.home() / "openvins_ws/src/open_vins/config/rpng_sim"
output = Path.home() / "openvins_ws/rescue-vio-config"
output.mkdir(parents=True, exist_ok=True)

# Camera optical axes: right, down, forward.
# The expanded SDF places base_link at z=0.24 and camera_link at z=0.242.
# Camera pose translation relative to primary IMU/base_link is (0.12, 0.03, 0.002).
focal = 640 / math.tan(1.74 / 2)
(output / "kalibr_imucam_chain.yaml").write_text(f"""%YAML:1.0
cam0:
  T_imu_cam:
    - [0.0, 0.0, 1.0, 0.12]
    - [-1.0, 0.0, 0.0, 0.03]
    - [0.0, -1.0, 0.0, 0.002]
    - [0.0, 0.0, 0.0, 1.0]
  cam_overlaps: []
  camera_model: pinhole
  distortion_coeffs: [0.0, 0.0, 0.0, 0.0]
  distortion_model: radtan
  intrinsics: [{focal:.9f}, {focal:.9f}, 640.0, 480.0]
  resolution: [1280, 960]
  rostopic: /vio/camera/image_raw
""")

def replace_values(config, values):
    for key, value in values.items():
        config, count = re.subn(
            rf"^([ ]*{re.escape(key)}):[^\n]*",
            lambda match: f"{match.group(1)}: {value}",
            config,
            flags=re.MULTILINE,
        )
        if count != 1:
            raise ValueError(f"Expected one setting for {key}, got {count}")
    return config

imu = replace_values((source / "kalibr_imu_chain.yaml").read_text(), {
    "rostopic": "/vio/imu",
    "update_rate": "250.0",
    # Sample standard deviations from the primary Gazebo IMU, scaled by sqrt(dt).
    # Positive conservative bias random-walk values are used for the pilot.
    "accelerometer_noise_density": "0.000434",
    "gyroscope_noise_density": "0.0000552",
    "accelerometer_random_walk": "0.0001",
    "gyroscope_random_walk": "0.00001",
})
(output / "kalibr_imu_chain.yaml").write_text(imu)
estimator = replace_values((source / "estimator_config.yaml").read_text(), {
    "use_stereo": "false",
    "max_cameras": "1",
    "calib_cam_extrinsics": "false",
    "calib_cam_intrinsics": "false",
    "calib_cam_timeoffset": "false",
    "calib_imu_intrinsics": "false",
    "calib_imu_g_sensitivity": "false",
    "gravity_mag": "9.8",
    "try_zupt": "true",
    "zupt_only_at_beginning": "true",
    "track_frequency": "15.0",
    "downsample_cameras": "true",
})
(output / "estimator_config.yaml").write_text(estimator)
print(output)
