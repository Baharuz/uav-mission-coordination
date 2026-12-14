# PostgreSQL database

The delivery schema has nine normalized tables: roles, users, drones, missions,
mission_assignments, waypoints, telemetry, alerts, and mission_status_history. Assignment is a junction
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
then run `004_permissions.sql`, `007_mission_status_history.sql` and
`008_px4_telemetry.sql`, `009_telemetry_event_id.sql` and `011_px4_ned_telemetry.sql` in that order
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
the PostgreSQL boundary. The check in `006_design_checks.sql` expects the
nine-table delivery schema. It counts the two business functions and the
mission-history trigger function. Migration 008 changes columns and a view
without adding a table. Migration 009 adds a nullable event UUID and its
unique constraint. The optional grid migration 010 adds two tables. Apply 012 after 010 and 011
to retain geographic grid support and enable shared NED routes.

Set `DATABASE_URL` in the Mission Service and Telemetry Service environments.


## Backup and restore verification

With access to a disposable PostgreSQL instance and the existing
`uav_app` and `uav_viewer` roles, run:

```sh
pg_dump --format=custom --file=atlas-delivery9.dump atlas_delivery9
createdb atlas_delivery9_restored
pg_restore --single-transaction --exit-on-error -d atlas_delivery9_restored atlas-delivery9.dump
psql -v ON_ERROR_STOP=1 -d atlas_delivery9_restored -f database/006_design_checks.sql
psql -v ON_ERROR_STOP=1 -d atlas_delivery9_restored -f scripts/verify-mission-history.sql
```

Use a new empty destination. For an existing installation, keep migrations
007 and 008 in their current order on this branch. Migration 009 accepts
the earlier matching event-ID migration. Migration 010 can be replayed
against the same grid tables from the local draft. It preserves their rows. The recorded run also compared normalized
schema dumps and every ordered table row. [Backup and restore evidence](../docs/validation/postgresql-backup-restore-9.txt)
