-- Run with psql on the nine-table delivery schema. Generated rows are rolled back.
-- Requires INSERT privileges on drones, telemetry, alerts and sequence usage.
\set ON_ERROR_STOP on
\timing on
BEGIN;

-- One hundred drones and 100,000 telemetry samples create realistic selectivity.
INSERT INTO drones(serial_number, name, model, status, battery_percent)
SELECT 'PERF-' || lpad(n::text, 3, '0'), 'Performance UAV ' || n,
       'Benchmark', 'idle', 75
FROM generate_series(1, 100) AS n;

CREATE TEMP TABLE perf_drone_ids AS
SELECT id, row_number() OVER (ORDER BY id) AS position
FROM drones WHERE serial_number LIKE 'PERF-%';

INSERT INTO telemetry(drone_id, recorded_at, altitude_m, battery_percent)
SELECT d.id, now() - (n * interval '1 second'), 100, 75
FROM generate_series(1, 100000) AS n
JOIN perf_drone_ids d ON d.position = ((n - 1) % 100) + 1;

-- A small open subset demonstrates the partial alert index.
INSERT INTO alerts(drone_id, severity, message, raised_at, resolved_at)
SELECT d.id, 'info', 'Performance sample', now() - (n * interval '1 minute'),
       CASE WHEN n % 100 = 0 THEN NULL ELSE now() END
FROM generate_series(1, 20000) AS n
JOIN perf_drone_ids d ON d.position = ((n - 1) % 100) + 1;

ANALYZE drones;
ANALYZE telemetry;
ANALYZE alerts;

SELECT id AS sample_drone_id FROM perf_drone_ids WHERE position = 1 \gset

\echo 'Indexed telemetry lookup: telemetry_drone_time_idx'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, recorded_at, altitude_m
FROM telemetry WHERE drone_id = :sample_drone_id
ORDER BY recorded_at DESC LIMIT 20;

\echo 'Forced sequential-scan comparison; this changes planner settings only in this transaction'
SET LOCAL enable_indexscan = off;
SET LOCAL enable_bitmapscan = off;
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, recorded_at, altitude_m
FROM telemetry WHERE drone_id = :sample_drone_id
ORDER BY recorded_at DESC LIMIT 20;
RESET enable_indexscan;
RESET enable_bitmapscan;

\echo 'Open alerts: alerts_open_idx'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, raised_at, message
FROM alerts WHERE resolved_at IS NULL
ORDER BY raised_at DESC LIMIT 20;

ROLLBACK;
