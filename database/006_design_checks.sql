-- Run after 001-003. Expected constraint failures are caught and reported.
\set ON_ERROR_STOP on
BEGIN;

\echo 'Entity count (expected: 8)'
SELECT count(*) AS entity_count
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r'
  AND c.relname IN ('roles', 'users', 'drones', 'missions',
    'mission_assignments', 'waypoints', 'telemetry', 'alerts');

\echo 'Constraint counts by type: c=CHECK, f=FK, n=NOT NULL, p=PK, u=UNIQUE'
SELECT con.contype, count(*) AS constraint_count
FROM pg_constraint con
JOIN pg_class c ON c.oid = con.conrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relname IN ('roles', 'users', 'drones',
  'missions', 'mission_assignments', 'waypoints', 'telemetry', 'alerts')
GROUP BY con.contype ORDER BY con.contype;

\echo 'Required columns (NOT NULL)'
SELECT count(*) AS not_null_columns
FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relname IN ('roles', 'users', 'drones',
  'missions', 'mission_assignments', 'waypoints', 'telemetry', 'alerts')
  AND a.attnum > 0 AND NOT a.attisdropped AND a.attnotnull;

\echo 'View, procedure, and function counts'
SELECT (SELECT count(*) FROM pg_views WHERE schemaname='public' AND viewname LIKE 'v_%') AS views,
  (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
   WHERE n.nspname='public' AND p.prokind='p' AND p.proname IN ('assign_drone','complete_mission')) AS procedures,
  (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
   WHERE n.nspname='public' AND p.prokind='f' AND p.proname IN ('drone_is_available','mission_duration_minutes')) AS functions;

DO $$
DECLARE caught boolean;
BEGIN
  caught := false;
  BEGIN
    INSERT INTO drones(serial_number, name, model, battery_percent)
    VALUES ('DESIGN-CHECK', 'Check', 'Test', 101);
  EXCEPTION WHEN check_violation THEN caught := true; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK was not enforced'; END IF;
  RAISE NOTICE 'CHECK: invalid battery rejected';

  caught := false;
  BEGIN
    INSERT INTO drones(serial_number, name, model) VALUES ('DESIGN-CHECK', 'Check', 'Test');
    INSERT INTO drones(serial_number, name, model) VALUES ('DESIGN-CHECK', 'Duplicate', 'Test');
  EXCEPTION WHEN unique_violation THEN caught := true; END;
  IF NOT caught THEN RAISE EXCEPTION 'UNIQUE was not enforced'; END IF;
  RAISE NOTICE 'UNIQUE: duplicate serial rejected';

  caught := false;
  BEGIN
    INSERT INTO telemetry(drone_id, altitude_m, battery_percent)
    VALUES (-1, 100, 80);
  EXCEPTION WHEN foreign_key_violation THEN caught := true; END;
  IF NOT caught THEN RAISE EXCEPTION 'FOREIGN KEY was not enforced'; END IF;
  RAISE NOTICE 'FOREIGN KEY: missing drone rejected';

  caught := false;
  BEGIN
    INSERT INTO drones(serial_number, name, model) VALUES (NULL, 'Missing serial', 'Test');
  EXCEPTION WHEN not_null_violation THEN caught := true; END;
  IF NOT caught THEN RAISE EXCEPTION 'NOT NULL was not enforced'; END IF;
  RAISE NOTICE 'NOT NULL: missing serial rejected';
END $$;

ROLLBACK;
