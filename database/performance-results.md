# Query performance demonstration

Run on PostgreSQL 18 with `database/005_performance_demo.sql`. The script added
100 temporary drones, 100,000 telemetry rows, and 20,000 alerts in a
transaction, analyzed the tables, ran the plans below, and rolled back.

| Query | Plan | Execution time | Data buffers |
| --- | --- | ---: | ---: |
| Latest 20 telemetry points for one drone | `Index Scan` on `telemetry_drone_time_idx` | 0.233 ms | 9 hit, 10 read |
| Same query with index scans disabled | `Seq Scan` and top-N sort | 46.934 ms | 7 hit, 827 read |
| Latest 20 unresolved alerts | `Index Scan` on `alerts_open_idx` | 0.112 ms | 5 hit, 4 read |

The sequential scan was **forced only for comparison** with `SET LOCAL
enable_indexscan = off` and `SET LOCAL enable_bitmapscan = off`. PostgreSQL
naturally selected both indexes for the indexed runs. These are single-run
observations, not a stable speedup guarantee; timings vary with hardware,
cache state, data distribution, and planner statistics. The script prints the
full `EXPLAIN (ANALYZE, BUFFERS)` plans so the demonstration can be repeated.
