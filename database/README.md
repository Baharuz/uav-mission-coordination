# PostgreSQL database

The base operational model has eight normalized entities: roles, users, drones, missions,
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
then run `004_permissions.sql` and `007_mission_status_history.sql` in that order
as an administrator. The viewer reads views and mission status history;
the application role can modify operational records. `v_users_masked` exposes
masked email addresses. Do not expose the underlying `users` table to viewers.
The gateway additionally checks viewer, operator, and admin API keys before
accessing data. Database roles remain the enforcement layer for direct SQL
connections. Configure distinct passwords and keep them outside Git.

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

`007_mission_status_history.sql` adds the `mission_status_history` entity and
its audit trigger. For existing missions the migration stores a baseline of
their current state. It records new missions and subsequent status changes
in the mission transaction. The two application procedures remain part of
the PostgreSQL boundary. The base-model check in `006_design_checks.sql`
reports the original eight entities and two SQL business functions for the
database course rubric.

Set `DATABASE_URL` in the Mission Service and Telemetry Service environments.

