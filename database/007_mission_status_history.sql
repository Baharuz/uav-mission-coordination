BEGIN;

CREATE TABLE mission_status_history (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  mission_id bigint NOT NULL REFERENCES missions(id) ON DELETE CASCADE,
  previous_status text CHECK (previous_status IN ('planned', 'active', 'completed', 'cancelled')),
  new_status text NOT NULL CHECK (new_status IN ('planned', 'active', 'completed', 'cancelled')),
  changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  CHECK (previous_status IS DISTINCT FROM new_status)
);

CREATE INDEX mission_status_history_mission_idx ON mission_status_history(mission_id, id);

-- Capture the current status of existing missions as a baseline.
-- Earlier transitions cannot be reconstructed from the current row.
INSERT INTO mission_status_history(mission_id, new_status)
SELECT id, status FROM missions;

CREATE FUNCTION record_mission_status_change() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    INSERT INTO public.mission_status_history(mission_id, new_status) VALUES (NEW.id, NEW.status);
  ELSIF OLD.status IS DISTINCT FROM NEW.status THEN
    INSERT INTO public.mission_status_history(mission_id, previous_status, new_status)
    VALUES (NEW.id, OLD.status, NEW.status);
  END IF;
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION record_mission_status_change() FROM PUBLIC;
CREATE TRIGGER mission_status_history_after_insert
AFTER INSERT ON missions
FOR EACH ROW EXECUTE FUNCTION record_mission_status_change();

CREATE TRIGGER mission_status_history_after_update
AFTER UPDATE OF status ON missions
FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)
EXECUTE FUNCTION record_mission_status_change();

GRANT SELECT ON mission_status_history TO uav_app, uav_viewer;

-- Use the same mission-before-drone lock order as application transitions.
CREATE OR REPLACE PROCEDURE assign_drone(p_mission_id bigint, p_drone_id bigint, p_operator_id bigint)
LANGUAGE plpgsql AS $$
DECLARE v_role text;
BEGIN
  PERFORM 1 FROM missions WHERE id = p_mission_id AND status = 'planned' FOR NO KEY UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Mission % is not planned', p_mission_id; END IF;
  PERFORM 1 FROM drones WHERE id = p_drone_id FOR UPDATE;
  IF NOT FOUND OR coalesce(drone_is_available(p_drone_id), false) = false THEN
    RAISE EXCEPTION 'Drone % is unavailable', p_drone_id;
  END IF;
  SELECT r.name INTO v_role FROM users u JOIN roles r ON r.id = u.role_id WHERE u.id = p_operator_id;
  IF v_role IS DISTINCT FROM 'operator' THEN RAISE EXCEPTION 'User % is not an operator', p_operator_id; END IF;
  INSERT INTO mission_assignments(mission_id, drone_id, operator_id)
  VALUES (p_mission_id, p_drone_id, p_operator_id);
END;
$$;

-- Use wall time after acquiring the lock, even when completion waited for activation.
CREATE OR REPLACE PROCEDURE complete_mission(p_mission_id bigint)
LANGUAGE plpgsql AS $$
BEGIN
  PERFORM 1 FROM missions WHERE id = p_mission_id AND status = 'active' FOR NO KEY UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Mission % is not active', p_mission_id; END IF;

  PERFORM d.id FROM mission_assignments a JOIN drones d ON d.id = a.drone_id
  WHERE a.mission_id = p_mission_id ORDER BY d.id FOR UPDATE OF d;
  UPDATE missions SET status = 'completed', completed_at = clock_timestamp() WHERE id = p_mission_id;
  UPDATE drones SET status = 'idle'
  WHERE id IN (SELECT drone_id FROM mission_assignments WHERE mission_id = p_mission_id);
END;
$$;

COMMIT;
