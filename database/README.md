# PostgreSQL database

The original course delivery has nine tables: roles, users, drones, missions,
mission_assignments, waypoints, telemetry, alerts, and mission_status_history. Assignment is a junction
table; telemetry is append-only event data. Primary, foreign, unique, not-null,
and check constraints enforce integrity. Six views, two procedures, and two
functions are defined in `002_logic.sql`.
The [ER diagrams and normalization rationale](../docs/database-design.md) map
the schema to the course design criteria.

Create a database, then run in order:

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/001_schema.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/002_logic.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/003_seed.sql
```

For database roles, create `uav_app` and `uav_viewer` with private passwords,
then run `004_permissions.sql`, `007_mission_status_history.sql`,
`008_px4_telemetry.sql` and `009_telemetry_event_id.sql` in that order for the course delivery
as an administrator. The viewer reads views and mission status history;
the application role can modify operational records. `v_users_masked` exposes
masked email addresses. Do not expose the underlying `users` table to viewers.
The gateway additionally checks viewer, operator, and admin API keys before
accessing data. Database roles remain the enforcement layer for direct SQL
connections. Configure distinct passwords and keep them outside Git.

### Select the schema before starting the services

| Profile | Tables | Files in a fresh database |
| --- | ---: | --- |
| `delivery` | 9 | 001–004, 007–009 |
| `atlas` | 10 | delivery, then 011, 013, 015 |
| `grid` | 12 | atlas plus 010 and 012 (survey grid only) |
| `sitl` | 16 | 001–004, 007–016 in ascending order |

For the current ATLAS dashboard, continue after 009 with the following files.
Use the database owner and apply only missing migrations.

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/011_px4_ned_telemetry.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/013_run_observations.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/015_handoff_approval.sql
```

For an existing ATLAS installation, apply 010 and 012 for the 12-table grid. Add 014 and 016 for the full 16-table SITL extension:

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/010_sitl_mission_grid.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/012_sitl_grid_ned.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/014_sitl_cell_authority.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/016_sitl_common_return.sql
```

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
# Detect the installed profile, then check the exact set of tables and required columns.
psql -X -v ON_ERROR_STOP=1 -d uav_missions -f database/006_design_checks.sql
# To require a specific profile use delivery, atlas, grid or sitl.
psql -v ON_ERROR_STOP=1 -v profile=atlas -d uav_missions -f database/006_design_checks.sql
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
the PostgreSQL boundary. The catalog check compares public table names against the selected profile.
It also checks the frame, uncertainty and approval fields in the extended schemas.
An incomplete set of tables or an incompatible explicit profile fails the check.
The two cell authority functions are included in the SITL function count.

Set `DATABASE_URL` in the Mission Service and Telemetry Service environments.


## Backup and restore verification

Run the following command at the repository root as a non-root Linux user with
Python 3.10+ and PostgreSQL 16 server and client tools on PATH. If needed, set
`PG_BIN` to the directory containing `initdb`, `pg_ctl`, `psql`, `createdb`,
`pg_dump` and `pg_restore`.

```sh
python3 scripts/verify-database-profiles.py
```

The verifier starts an isolated cluster on a private Unix socket with TCP disabled.
It creates roles, loads sample data including [extension records](examples/restore-extension-fixtures.sql),
and restores each archive into a separate empty database. It compares schema
dumps including grants, every table's row count and SHA-256, and sequence states.
It then runs integrity, trigger, transaction and query-plan tests. The temporary
cluster and test archives are removed on exit. This is a restore drill using
synthetic data. Keep operational backups separately. The test roles exist in the
same cluster because per-database dumps do not include global role definitions.
[Recorded results for all profiles](../docs/validation/postgresql-profiles.txt).

For a manual check of the original course delivery, with access to a disposable PostgreSQL instance and the existing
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
