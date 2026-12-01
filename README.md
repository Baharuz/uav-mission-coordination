# UAV Mission Coordination

Vue dashboard, Node API gateway, gRPC telemetry demo, and PostgreSQL mission database.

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
In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

The dashboard uses the database-backed `/api/fleet`, `/api/missions`, and
`/api/alerts` endpoints. Set `VITE_API_URL` if the gateway is not on port 3000.
The existing `/api/drones` gRPC endpoint remains a separate telemetry demo and
requires `node services/telemetry-service/server.js`.
