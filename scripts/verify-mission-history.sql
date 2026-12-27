\set ON_ERROR_STOP on
BEGIN;

DO $$
DECLARE
  demo_mission_id bigint;
  history_count integer;
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_trigger
    WHERE tgrelid = 'missions'::regclass
      AND tgname = 'mission_status_history_after_update' AND tgenabled <> 'D'
  ) THEN
    RAISE EXCEPTION 'mission_status_history_after_update is missing or disabled';
  END IF;

  INSERT INTO missions(name, created_by)
  VALUES ('Mission history verification', (SELECT min(id) FROM users))
  RETURNING id INTO demo_mission_id;

  SELECT count(*) INTO history_count FROM mission_status_history
  WHERE mission_id = demo_mission_id;
  IF history_count <> 1 OR NOT EXISTS (
    SELECT 1 FROM mission_status_history
    WHERE mission_id = demo_mission_id AND previous_status IS NULL AND new_status = 'planned'
  ) THEN
    RAISE EXCEPTION 'Expected exactly one planned history row on creation';
  END IF;
  RAISE NOTICE 'Mission creation records initial planned status: OK';

  UPDATE missions SET name = 'Renamed mission' WHERE id = demo_mission_id;
  UPDATE missions SET status = 'planned' WHERE id = demo_mission_id;
  SELECT count(*) INTO history_count FROM mission_status_history
  WHERE mission_id = demo_mission_id;
  IF history_count <> 1 THEN
    RAISE EXCEPTION 'Metadata update or unchanged status produced a history row';
  END IF;
  RAISE NOTICE 'Metadata and unchanged status updates do not create history: OK';

  UPDATE missions SET status = 'cancelled' WHERE id = demo_mission_id;
  UPDATE missions SET status = 'cancelled' WHERE id = demo_mission_id;
  SELECT count(*) INTO history_count FROM mission_status_history
  WHERE mission_id = demo_mission_id;
  IF history_count <> 2 OR NOT EXISTS (
    SELECT 1 FROM mission_status_history
    WHERE mission_id = demo_mission_id AND previous_status = 'planned' AND new_status = 'cancelled'
  ) THEN
    RAISE EXCEPTION 'Expected exactly one planned-to-cancelled history row';
  END IF;
  RAISE NOTICE 'Real status transition produces exactly one history row: OK';
END;
$$;

ROLLBACK;
