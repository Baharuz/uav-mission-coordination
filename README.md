# UAV Mission Coordination

ATLAS Vue dashboard, Node API Gateway, Apache Camel, Mission Service, Telemetry Service, and PostgreSQL.

For the database course presentation, use the
[slide content](docs/presentation-content.md) and [live demo runbook](docs/demo-runbook.md).

[ATLAS uçuş öncesi hava kontrolü ve başlatma kuralları](docs/mission-preflight.md)

## Run the database-backed dashboard

Install PostgreSQL and create a database named `uav_missions`. From the repository
root, execute the SQL files in order:

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/001_schema.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/002_logic.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/003_seed.sql
```

Create restricted `uav_app` and `uav_viewer` roles with distinct private
passwords. Apply the permissions and mission history migration as the database
owner or administrator. For an existing database that already has the roles
and permissions, apply missing migrations 007–009 in order.

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/004_permissions.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/007_mission_status_history.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/008_px4_telemetry.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/009_telemetry_event_id.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/011_px4_ned_telemetry.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/013_run_observations.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/015_handoff_approval.sql
```

With Node 22.18+ or 24.12+, start Mission Service in its own terminal:

```sh
cd services/mission-service
npm ci
# Copy .env.example to .env and set DATABASE_URL.
npm start
```

For telemetry and gRPC, start Telemetry Service in another terminal.
`DATABASE_URL` is required and must point to the same database as Mission Service:

```sh
cd services/telemetry-service
npm ci
# Copy .env.example to .env and set DATABASE_URL.
npm start
```

Start the API Gateway in another terminal:

```sh
cd services/api-gateway
npm ci
# Copy .env.example to .env and set the API keys.
npm start
```

Set three distinct, long random API keys in `.env`. The dashboard asks for one
key before reading data. Viewer keys can read the dashboard and mission history. Operator and admin
keys can also create and change missions. The admin key can read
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
The existing `/api/drones` endpoint uses Telemetry Service over gRPC.
`MISSION_SERVICE_URL` defaults to `http://127.0.0.1:3001`. The gateway itself
uses no PostgreSQL connection.

## Apache Camel integration

The [integration service](services/integration-service/README.md) bridges SOAP
fleet queries to the API gateway and routes RabbitMQ demo readings to the
telemetry service, with a dead-letter queue for rejected messages.

See the [six-layer architecture and verification guide](docs/architecture.md) for
the service boundaries, API contracts, and end-to-end smoke test.

## Live PX4 SITL telemetry

See the [three-vehicle Ubuntu setup and disconnect verification](docs/px4-sitl-fleet.md)
for the PostgreSQL migration, UDP mappings, and recorded results.

## Concurrent SOAP demo and smoke checks

Camel ESB listens on 8081 (`SOAP_PORT`); the separate [Python Fleet SOAP](services/fleet-soap/README.md) listens on 8082 (`FLEET_SOAP_PORT`). Do not export a shared `SOAP_PORT=8081` into the Python service; use `FLEET_SOAP_PORT=8082` explicitly if necessary. The Python WSDL/client defaults and advertised address use 8082. See [local demo checks](docs/local-demo-checks.md) for installation, builds and isolated integration verification.

## Delivery scope and verification

The original course schema has 9 tables. ATLAS uses 10 including mission
handoff history. The presentation grid adds two tables (12 total). The full SITL installation has 16 including the grid, cell
authority, return command and landing outcomes. See the
[ER diagrams and normalization](docs/database-design.md),
[installation profiles](database/README.md#select-the-schema-before-starting-the-services),
[backup and restore checks](docs/validation/postgresql-profiles.txt) and
[recorded validation results](docs/validation/README.md). The
[delivery review](docs/delivery-review.md) records branch and project board checks.

Optional examples: [RabbitMQ retry and deduplication](services/telemetry-queue/README.md),
[direct Gazebo telemetry and mission handoff](simulation/README.md),
and [the three-aircraft SITL grid](docs/px4-sitl-sweep.md).
