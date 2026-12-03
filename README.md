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
