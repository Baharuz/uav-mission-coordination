# Query performance demonstration

Measured on Ubuntu with PostgreSQL 16.16 and the nine-table delivery
schema. Run `psql -v ON_ERROR_STOP=1 -d atlas_delivery9 -f database/005_performance_demo.sql`
on a disposable database initialized with migrations 001–004 and 007–009.
The run inserted 100 synthetic drones, 100,000 telemetry rows and 20,000
alerts inside a transaction, ran `ANALYZE`, then rolled back.

| Query | Plan | Execution time | Shared buffer hits |
| --- | --- | ---: | ---: |
| Latest 20 telemetry points for one drone | `Index Scan` using `telemetry_drone_time_idx` | 0.018 ms | 18 |
| Same query with index and bitmap scans disabled | `Seq Scan` and top-N sort | 3.975 ms | 935 |
| Latest 20 unresolved alerts | `Index Scan` using `alerts_open_idx` | 0.015 ms | 9 |

The sequential scan was forced for comparison. Each figure is a
single-run observation and depends on the machine, cache and dataset.
The rollback check found zero synthetic drones.
[Full EXPLAIN (ANALYZE, BUFFERS) output](../docs/validation/postgresql-performance-9.txt)
