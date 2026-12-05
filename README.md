# UAV Mission Coordination

Vue dashboard, Node API gateway, gRPC telemetry demo, and PostgreSQL mission database.

For the database course presentation, use the
[slide content](docs/presentation-content.md) and [live demo runbook](docs/demo-runbook.md).

## Run the database-backed dashboard

Install PostgreSQL and create a database named `uav_missions`. From the repository
root, execute the SQL files in order:

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/001_schema.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/002_logic.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/003_seed.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/007_px4_telemetry.sql
```

Create a restricted `uav_app` login with a private password, then apply
`database/004_permissions.sql` as an administrator. See
[`database/README.md`](database/README.md) for the entity model, access roles,
and performance demonstration.

```sh
cd services/api-gateway
npm ci
```

Copy `.env.example` to `.env`, set the actual `DATABASE_URL`, then run `npm start`.
Set three distinct, long random API keys in `.env`. The dashboard asks for one
key before reading data. Viewer keys can read the dashboard; operator and admin
keys can also call the mission procedure endpoints. The admin key can read
`/api/users`, which returns masked email addresses.
Set `FRONTEND_ORIGIN` to the actual Vue development origin if it differs from
`http://localhost:5173`.
In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

The dashboard uses the database-backed `/api/fleet`, `/api/missions`, and
`/api/alerts` endpoints. Set `VITE_API_URL` if the gateway is not on port 3000.
The browser holds the key only in memory, so it must be entered again after a
reload. Use HTTPS when exposing the API beyond localhost. These shared role
keys demonstrate role separation; individual user login and audit trails are
not implemented.
The existing `/api/drones` gRPC endpoint remains a separate telemetry demo and
requires `node services/telemetry-service/server.js`.

## Live telemetry from PX4 SITL

The single-vehicle demo uses the PX4 x500 model in Gazebo Harmonic.
For an existing database, apply `database/007_px4_telemetry.sql` as its
owner before starting the updated gateway. This migration preserves the
existing drone and telemetry records.

Start PX4 SITL from the PX4-Autopilot checkout. See the
[PX4 Gazebo setup](https://docs.px4.io/main/en/sim_gazebo_gz/index.html).

```sh
HEADLESS=1 make px4_sitl gz_x500
```

From this repository, install the subscriber dependencies with Python 3.11+
and start the service:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r services/telemetry-service/px4-telemetry-requirements.txt
python services/telemetry-service/px4_telemetry.py --serial UAV-001
```

The default address is `udpin://127.0.0.1:14540`. Override it with
`--address` when PX4 uses a different local port. The serial must already
exist in PostgreSQL. The subscriber requires MAVLink system ID 1 by default.
Use `--system-id` if the SITL instance uses a different ID. Use one subscriber for the selected serial, and keep
the direct Gazebo demo writer stopped for that record.

The subscriber uses the gateway's `.env` or an exported `DATABASE_URL`.
It records latitude, longitude, relative altitude and battery about once
per second, and updates the drone's battery and flight state in the same
database statement. The fleet table refreshes automatically. Disconnecting
PX4 or stopping the subscriber leaves the last sample visible and switches
the connection status to **Bağlantı kesildi** after at most about six seconds
plus the next panel refresh.

For the single-vehicle demo, wait for PX4's ready message before using
`commander takeoff` in the SITL console. The x500 battery depletes while
airborne according to PX4's simulator settings. See
[PX4 simulated battery behavior](https://docs.px4.io/main/en/simulation/failsafes.html#low-battery).

The original direct Gazebo smoke demo remains available via
`simulation/telemetry.sdf` and `services/api-gateway/gazebo-telemetry.js`.
It uses Gazebo odometry without the PX4 SITL runtime.

### Three vehicles with the same live telemetry flow

Stop the old single-vehicle subscriber before starting the fleet launcher.
Keep the gateway, dashboard and migration `007` as they are. The three drone
serials from `003_seed.sql` must already exist. No new migration is needed.
The demo's `UAV-003` model label is seeded as `Fixed Wing`; when using three
x500s, that descriptive label can be updated separately to `Quadcopter`.

| PX4 instance | MAVLink system ID | Subscriber UDP port | Database serial |
|---|---|---|---|
| 0 | 1 | 14540 | UAV-001 |
| 1 | 2 | 14541 | UAV-002 |
| 2 | 3 | 14542 | UAV-003 |

Use the existing first vehicle (`HEADLESS=1 make px4_sitl gz_x500`, instance 0).
Once Gazebo is running, open two more terminals in **PX4-Autopilot** and run
one command in each. Different spawn positions keep the vehicles apart:

```sh
PX4_GZ_STANDALONE=1 PX4_SYS_AUTOSTART=4001 PX4_GZ_MODEL_POSE="3,0" PX4_SIM_MODEL=gz_x500 ./build/px4_sitl_default/bin/px4 -i 1
```

```sh
PX4_GZ_STANDALONE=1 PX4_SYS_AUTOSTART=4001 PX4_GZ_MODEL_POSE="0,3" PX4_SIM_MODEL=gz_x500 ./build/px4_sitl_default/bin/px4 -i 2
```

These follow [PX4's multi-vehicle startup instructions](https://docs.px4.io/main/en/sim_gazebo_gz/multi_vehicle_simulation).
The mapping above assumes default PX4 SITL IDs and offboard ports. If parameters
were previously changed, check `param show MAV_SYS_ID` and `mavlink status`
in each PX4 console. Each reader checks the received system ID before writing.
For custom ports/IDs, run `px4_telemetry.py` separately with its existing
`--serial`, `--system-id` and `--address` options instead of the launcher.

In this repository, with the existing Python environment activated, run:

```sh
python services/telemetry-service/px4_fleet.py
```

This starts three independent copies of the proven subscriber. Each keeps its
own MAVSDK instance, connection state and database connection. If a reader
exits, only that reader is restarted after five seconds. Ctrl+C stops all
readers and lets them mark their own records disconnected. Do not also run
the old subscriber or direct Gazebo writer for these serials.

Acceptance check on the simulator machine:

1. Open the fleet table: all three rows should receive recent samples.
2. In one PX4 console, wait for readiness, then run `commander takeoff`.
   Only the matching row's in-air status and altitude should change.
3. Stop just that PX4 instance: only its row should become disconnected;
   its last measurement time should remain visible while the other two update.
4. Restart that instance with the same ID and port: its samples should resume.
5. Stop the launcher: all three rows should become disconnected.

The process isolation/restart/shutdown test needs only Python 3.11+:

```sh
python -m unittest discover -s services/telemetry-service/tests -v
```

It uses temporary stand-in subscriber processes; it does not replace the live
three-vehicle acceptance check above.

## Database and SOA demonstrations

- [Database migrations and exercises](database/README.md)
- [Fleet WSDL, SOAP and UDDI](services/fleet-soap/README.md)
- [RabbitMQ telemetry and Windows Docker Compose](services/telemetry-queue/README.md)
- [Verification records and sample artifacts](docs/validation/)
