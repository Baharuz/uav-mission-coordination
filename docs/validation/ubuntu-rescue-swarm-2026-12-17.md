# Ubuntu Rescue Swarm validation, 17 December 2026

Both stages ran locally on Ubuntu 24.04.4 LTS (amd64), with Gazebo Sim 8.16.0 and PX4 Gazebo SITL 1.18.0~beta1-noble. The EKF2 driver changes used for the successful Stage A run are recorded in commit `76fd7e3`. Stage B ran with that commit checked out.

## Stage A

Three simulated vehicles flew four GNSS-free odometry cases. The successful run produced 12 RMSE results, 1,917 CSV measurements and three confirmed landings and disarms.

| Case | Horizontal estimate RMSE across vehicles (m) |
|---|---:|
| Baseline | 0.168–0.170 |
| Bias | 0.794–0.797 |
| Delay | 0.958–0.965 |
| Covariance | 0.337–0.346 |

External position and height fusion flags were active in all armed ULog estimator samples (108, 108 and 107 by vehicle). GNSS position, velocity, height and yaw fusion counts were zero. [Measurements](ubuntu-stage-a-ekf2.csv)

## Stage B

Local mission 3 used the `gazebo-default-world-ned` frame. All six distinct cells were visited, each vehicle visited two cells, and all three returned to their local launch points, landed and disarmed.

| Vehicle | Valid airborne PostgreSQL samples | Armed ULog samples |
|---|---:|---:|
| UAV-001 | 21 | 41 |
| UAV-002 | 30 | 50 |
| UAV-003 | 28 | 52 |

External position and height fusion flags were active in all armed ULog samples. GNSS position, velocity, height and yaw fusion counts were zero. [API progress and PostgreSQL counts](ubuntu-stage-b-mission-3.json)

Raw ULogs and Gazebo recordings are retained locally. An ATLAS screenshot was not captured for this run.
