-- Detect the installed schema, or require delivery, atlas, grid or sitl via -v profile=...
\set ON_ERROR_STOP on
\if :{?profile}
\else
  -- Select the most advanced extension present, then check every expected name below.
  SELECT CASE
    WHEN to_regclass('public.sitl_cell_authority') IS NOT NULL
      OR to_regclass('public.sitl_common_return_event') IS NOT NULL THEN 'sitl'
    WHEN to_regclass('public.sitl_mission_runs') IS NOT NULL THEN 'grid'
    WHEN to_regclass('public.mission_handoff_history') IS NOT NULL THEN 'atlas'
    ELSE 'delivery'
  END AS profile \gset
\endif
BEGIN;

\echo 'Public base tables for' :profile
SELECT set_config('atlas.check_profile', :'profile', true) AS check_profile \gset
SELECT count(*) AS entity_count
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r';

DO $$
DECLARE
  profile text := current_setting('atlas.check_profile');
  expected text[] := ARRAY['roles','users','drones','missions','mission_assignments',
                           'waypoints','telemetry','alerts','mission_status_history'];
  actual text[];
BEGIN
  IF profile NOT IN ('delivery','atlas','grid','sitl') THEN
    RAISE EXCEPTION 'Unknown schema profile: %', profile;
  END IF;
  IF profile IN ('atlas','grid','sitl') THEN
    expected := array_append(expected, 'mission_handoff_history');
    IF NOT EXISTS (SELECT FROM information_schema.columns WHERE table_schema='public'
                   AND table_name='mission_handoff_history' AND column_name='approved_at')
       OR NOT EXISTS (SELECT FROM information_schema.columns WHERE table_schema='public'
                      AND table_name='telemetry' AND column_name='mission_north_m')
       OR NOT EXISTS (SELECT FROM information_schema.columns WHERE table_schema='public'
                      AND table_name='telemetry' AND column_name='horizontal_uncertainty_m') THEN
      RAISE EXCEPTION 'ATLAS requires migrations 011, 013 and 015';
    END IF;
  END IF;
  IF profile IN ('grid','sitl') THEN
    expected := expected || ARRAY['sitl_mission_runs','sitl_mission_cells'];
    IF NOT EXISTS (SELECT FROM information_schema.columns WHERE table_schema='public'
                   AND table_name='sitl_mission_runs' AND column_name='mission_frame_id') THEN
      RAISE EXCEPTION 'SITL requires migration 012';
    END IF;
  END IF;
  IF profile = 'sitl' THEN
    expected := expected || ARRAY['sitl_cell_authority','sitl_cell_authority_events',
                                  'sitl_common_return_event','sitl_return_outcomes'];
  END IF;
  SELECT array_agg(tablename::text ORDER BY tablename) INTO actual
  FROM pg_tables WHERE schemaname = 'public';
  IF actual IS NULL OR NOT (actual @> expected AND expected @> actual) THEN
    RAISE EXCEPTION 'Unexpected tables for %: %', profile, actual;
  END IF;
END $$;

\echo 'Constraint counts (NOT NULL is counted separately as a column property)'
\echo 'CHECK | FOREIGN KEY | PRIMARY KEY | UNIQUE'
SELECT count(*) FILTER (WHERE con.contype = 'c') AS "CHECK",
       count(*) FILTER (WHERE con.contype = 'f') AS "FOREIGN KEY",
       count(*) FILTER (WHERE con.contype = 'p') AS "PRIMARY KEY",
       count(*) FILTER (WHERE con.contype = 'u') AS "UNIQUE"
FROM pg_constraint con JOIN pg_class c ON c.oid = con.conrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r';

\echo 'NOT NULL'
SELECT count(*) AS not_null_columns
FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r'
  AND a.attnum > 0 AND NOT a.attisdropped AND a.attnotnull;

\echo 'Application objects in public'
\echo 'views | procedures | functions | triggers | indexes'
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
