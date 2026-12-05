# PostgreSQL database

The operational model has eight normalized entities: roles, users, drones, missions,
mission_assignments, waypoints, telemetry, and alerts. Assignment is a junction
table; telemetry is append-only event data. Primary, foreign, unique, not-null,
and check constraints enforce integrity. Six views, two procedures, and two
functions are defined in `002_logic.sql`.
The [ER diagram and normalization rationale](../docs/database-design.md) map
the schema to the course design criteria.

Create a database, then run in order:

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/001_schema.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/002_logic.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/003_seed.sql
```

For database roles, create `uav_app` and `uav_viewer` with private passwords,
then run `004_permissions.sql` as an administrator. The viewer reads only views;
the application role can modify operational records. `v_users_masked` exposes
masked email addresses. Do not expose the underlying `users` table to viewers.
The gateway additionally checks viewer, operator, and admin API keys before
accessing data. Database roles remain the enforcement layer for direct SQL
connections. Configure distinct passwords and keep them outside Git.

### Additional database and course demos

After `004_permissions.sql`, apply `007_px4_telemetry.sql` for the PX4
gateway, `008_mission_status_history.sql` for the mission history trigger,
and `009_telemetry_event_id.sql` for the RabbitMQ consumer as the database
owner. The RabbitMQ Compose demo initializes its own seeded database and
only needs migrations 001, 002, 003, and 009.

Run [the transaction and procedure demo](examples/iha-transaction-procedure-demo.sql)
on an isolated seeded test database after migrations 004 and 008. Compare
[the fleet and mission queries](examples/iha-karmasik-sorgular.sql) with the
[restore verification](../docs/validation/iha-veritabani-dogrulama.txt).

Performance demonstration:

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/005_performance_demo.sql
```

The script inserts 100,000 telemetry rows and 20,000 alerts inside a
transaction, runs `EXPLAIN (ANALYZE, BUFFERS)` for a latest-telemetry lookup,
forces a sequential scan for comparison, then checks the partial open-alert
index. `ROLLBACK` removes all generated rows. Compare the scan type, execution
time, and buffer reads. Timings vary by machine and cache state; the forced
sequential scan is a demonstration, not a claim about PostgreSQL's natural
choice on every dataset.
One measured run is recorded in [`performance-results.md`](performance-results.md).

Integrity and rubric counts can be checked without retaining test data:

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/006_design_checks.sql
```

Procedure examples:

```sql
-- Use an existing planned mission ID, an available drone ID, and an operator ID.
CALL assign_drone(2, 2, 2);
CALL complete_mission(1);
```

Use `DATABASE_URL` in the gateway environment for the database connection.

