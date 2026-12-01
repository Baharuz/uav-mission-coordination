# PostgreSQL migrations

Create the database once, then run from the repository root (PowerShell or Bash):

```sh
psql -U postgres -c "CREATE DATABASE uav_mission;"
psql -X -v ON_ERROR_STOP=1 -U postgres -d uav_mission -f database/migrate.sql
psql -X -v ON_ERROR_STOP=1 -U postgres -d uav_mission -f database/tests/schema_integrity.sql
```

`psql` prompts for the local password. Use your host/port options if needed. Do not put credentials in Git.

`migrate.sql` applies 001 and 002 in one transaction, takes an advisory lock and records versions in `schema_migrations`. Re-running skips recorded versions. A SQL error rolls back all pending migrations. Run the migration entry point rather than individual numbered files. Applied migrations must not be edited; add a new version and register it in the entry point.

Existing installations created with `001_init.sql` can run the same command. The original `drones` table and rows are preserved. This assumes the original table definition has not been manually changed. Back up any important database before upgrading. No destructive automatic down migration is supplied.

The integrity test inserts temporary records and rolls back its transaction. Identity sequence gaps after tests are normal.

## Model

Eight domain entities (the migration history table is infrastructure):

| Table | Purpose / relationship |
| --- | --- |
| users | Operator identity; one user creates many missions |
| drones | UAV identity and existing current-state fields |
| missions | Independently assignable work unit; belongs to its creator |
| mission_cells | Many scan cells per mission; cell code unique within mission |
| mission_assignments | Historical/pending/active execution authority for a mission and UAV |
| telemetry_records | Timestamped local-coordinate samples per UAV; optional assignment |
| handover_events | Transfer attempts between assignments belonging to the same mission |
| energy_evaluations | Timestamped fixed-threshold or route/uncertainty decisions |

Names and mission descriptions are stored once and referenced by keys. The many-to-many history between drones and missions is represented by assignments. Cells depend on their mission, not on an operator or drone. Telemetry and energy decisions are time-series records, separate from identity data. Existing `drones.battery/status/altitude` fields remain as a compatibility snapshot for the current service; writing telemetry does not automatically update this snapshot yet.

Each mission is one assignable unit. Parallel UAV work uses separate missions with separate cells. If one parent operation must contain multiple simultaneously assigned areas, introduce an operation/segment model in a later migration; do not remove the active-assignment guards.

## Integrity and lifecycle

- Primary keys, foreign keys, NOT NULL, UNIQUE and CHECK constraints.
- RESTRICT deletes preserve mission, telemetry and handover history.
- A mission and a drone can each have at most one assignment with `status='active'`.
- Pending assignments are allowed alongside the current active assignment.
- Telemetry/energy assignment IDs must belong to the indicated drone; handover assignments must belong to the indicated mission.
- Local x/y coordinates may be negative; non-finite values are rejected. Battery is 0–100; altitude is non-negative.
- Expiry does not change assignment status automatically. The future coordination service/procedure must mark expired/released authority before activating its replacement, inside one transaction. It must also validate acknowledgements, timeouts and candidate eligibility. This migration alone does not implement the handover protocol.
- `users.role` is application data, not PostgreSQL authorization. Database roles, grants, masking, five views, two procedures and two functions remain subsequent work.

## Indexes

Foreign-key access paths, per-drone latest telemetry/energy, mission assignment history and handover history are indexed. Partial unique indexes enforce active authority. Benchmark real queries using `EXPLAIN (ANALYZE, BUFFERS)` with representative data before claiming a measured performance gain.

## Verification

`tests/schema_integrity.sql` verifies a complete valid record chain and eight rejection cases: invalid battery, missing creator, duplicate cell, duplicate active mission, duplicate active drone, mismatched telemetry drone, cross-mission handover and missing route-energy estimates.
