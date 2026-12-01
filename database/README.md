# PostgreSQL database

The operational model has eight normalized entities: roles, users, drones, missions,
mission_assignments, waypoints, telemetry, and alerts. Assignment is a junction
table; telemetry is append-only event data. Primary, foreign, unique, not-null,
and check constraints enforce integrity. Six views, two procedures, and two
functions are defined in `002_logic.sql`.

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

Performance demonstration:

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM telemetry WHERE drone_id = 1 ORDER BY recorded_at DESC LIMIT 20;
```

`telemetry_drone_time_idx` supports this query; the partial `alerts_open_idx`
supports the open-alert list. Small demo data may lead PostgreSQL to prefer a
sequential scan, so compare plans after loading representative data.

Procedure examples:

```sql
-- Use an existing planned mission ID, an available drone ID, and an operator ID.
CALL assign_drone(2, 2, 2);
CALL complete_mission(1);
```

Use `DATABASE_URL` in the gateway environment for the database connection.

