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

## Live Gazebo telemetry

Start the PostgreSQL-backed dashboard as above. With Gazebo Sim installed, run
the following from the repository root in a Bash terminal:

```sh
export GZ_PARTITION=uav-telemetry-demo
gz sim -s -r simulation/telemetry.sdf
```

In a second terminal, start the subscriber. It uses the gateway's local
`.env` and writes about one altitude sample per second for the seeded
`UAV-001` airframe.

```sh
export GZ_PARTITION=uav-telemetry-demo
cd services/api-gateway
node gazebo-telemetry.js
```

The fleet table refreshes automatically and shows the latest altitude and
timestamp. The demo uses the stored battery percentage and leaves geographic
coordinates empty because the simulation publishes local odometry.
Set `GAZEBO_DRONE_SERIAL` to select a different existing airframe or
`GAZEBO_ODOMETRY_TOPIC` to subscribe to a different topic.

To see the altitude change, publish a short climb in a third terminal and
then stop the simulated model:

```sh
export GZ_PARTITION=uav-telemetry-demo
gz topic -t /model/demo_uav/cmd_vel -m gz.msgs.Twist -p 'linear {z:0.25}'
sleep 3
gz topic -t /model/demo_uav/cmd_vel -m gz.msgs.Twist -p 'linear {z:0}'
```
