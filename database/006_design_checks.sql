-- Run after 001–004 and 007–009 on the nine-table delivery schema.
\set ON_ERROR_STOP on
BEGIN;

\echo 'Public base tables (expected: 9)'
SELECT count(*) AS entity_count
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r';

DO $$
BEGIN
  IF (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
      WHERE n.nspname = 'public' AND c.relkind = 'r') <> 9
     OR to_regclass('public.mission_status_history') IS NULL THEN
    RAISE EXCEPTION 'Expected the nine-table delivery schema including mission_status_history';
  END IF;
END $$;

\echo 'Constraint counts (NOT NULL is counted separately as a column property)'
SELECT count(*) FILTER (WHERE con.contype = 'c') AS "CHECK",
       count(*) FILTER (WHERE con.contype = 'f') AS "FOREIGN KEY",
       count(*) FILTER (WHERE con.contype = 'p') AS "PRIMARY KEY",
       count(*) FILTER (WHERE con.contype = 'u') AS "UNIQUE"
FROM pg_constraint con JOIN pg_class c ON c.oid = con.conrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r';

SELECT count(*) AS not_null_columns
FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r'
  AND a.attnum > 0 AND NOT a.attisdropped AND a.attnotnull;

\echo 'Application objects in public'
SELECT (SELECT count(*) FROM pg_views WHERE schemaname = 'public') AS views,
       (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public' AND p.prokind = 'p') AS procedures,
       (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public' AND p.prokind = 'f') AS functions,
       (SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND NOT t.tgisinternal) AS triggers,
       (SELECT count(*) FROM pg_indexes WHERE schemaname = 'public') AS indexes;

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
