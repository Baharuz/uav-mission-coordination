BEGIN;

CREATE FUNCTION mission_duration_minutes(p_mission_id bigint)
RETURNS numeric LANGUAGE sql STABLE AS $$
  SELECT CASE WHEN started_at IS NULL THEN NULL
    ELSE round((extract(epoch FROM (coalesce(completed_at, now()) - started_at)) / 60)::numeric, 1)
  END FROM missions WHERE id = p_mission_id;
$$;

CREATE FUNCTION drone_is_available(p_drone_id bigint)
RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT d.status = 'idle' AND d.battery_percent >= 20
    AND NOT EXISTS (
      SELECT 1 FROM mission_assignments a JOIN missions m ON m.id = a.mission_id
      WHERE a.drone_id = d.id AND m.status = 'active'
    ) FROM drones d WHERE d.id = p_drone_id;
$$;

CREATE PROCEDURE assign_drone(p_mission_id bigint, p_drone_id bigint, p_operator_id bigint)
LANGUAGE plpgsql AS $$
DECLARE v_role text;
BEGIN
  PERFORM 1 FROM drones WHERE id = p_drone_id FOR UPDATE;
  IF NOT FOUND OR coalesce(drone_is_available(p_drone_id), false) = false THEN
    RAISE EXCEPTION 'Drone % is unavailable', p_drone_id;
  END IF;
  PERFORM 1 FROM missions WHERE id = p_mission_id AND status = 'planned' FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Mission % is not planned', p_mission_id; END IF;
  SELECT r.name INTO v_role FROM users u JOIN roles r ON r.id = u.role_id WHERE u.id = p_operator_id;
  IF v_role IS DISTINCT FROM 'operator' THEN RAISE EXCEPTION 'User % is not an operator', p_operator_id; END IF;
  INSERT INTO mission_assignments(mission_id, drone_id, operator_id)
  VALUES (p_mission_id, p_drone_id, p_operator_id);
END;
$$;

CREATE PROCEDURE complete_mission(p_mission_id bigint)
LANGUAGE plpgsql AS $$
BEGIN
  UPDATE missions SET status = 'completed', completed_at = now()
  WHERE id = p_mission_id AND status = 'active';
  IF NOT FOUND THEN RAISE EXCEPTION 'Mission % is not active', p_mission_id; END IF;
  UPDATE drones SET status = 'idle'
  WHERE id IN (SELECT drone_id FROM mission_assignments WHERE mission_id = p_mission_id);
END;
$$;

CREATE VIEW v_fleet_status AS
SELECT d.id, d.serial_number, d.name, d.model, d.status, d.battery_percent,
  drone_is_available(d.id) AS available
FROM drones d;

CREATE VIEW v_active_missions AS
SELECT m.id, m.name, m.started_at, count(a.drone_id)::integer AS drone_count,
  mission_duration_minutes(m.id) AS duration_minutes
FROM missions m LEFT JOIN mission_assignments a ON a.mission_id = m.id
WHERE m.status = 'active' GROUP BY m.id;

CREATE VIEW v_latest_telemetry AS
SELECT DISTINCT ON (t.drone_id) t.drone_id, t.mission_id, t.recorded_at,
  t.latitude, t.longitude, t.altitude_m, t.battery_percent
FROM telemetry t ORDER BY t.drone_id, t.recorded_at DESC, t.id DESC;

CREATE VIEW v_mission_summary AS
SELECT m.id, m.name, m.status, m.created_at, m.started_at, m.completed_at,
  count(DISTINCT a.drone_id)::integer AS drone_count,
  count(DISTINCT w.id)::integer AS waypoint_count,
  mission_duration_minutes(m.id) AS duration_minutes
FROM missions m LEFT JOIN mission_assignments a ON a.mission_id = m.id
LEFT JOIN waypoints w ON w.mission_id = m.id GROUP BY m.id;

CREATE VIEW v_open_alerts AS
SELECT a.id, a.drone_id, d.name AS drone_name, a.mission_id, a.severity,
  a.message, a.raised_at
FROM alerts a JOIN drones d ON d.id = a.drone_id WHERE a.resolved_at IS NULL;

CREATE VIEW v_users_masked AS
SELECT u.id, u.display_name, r.name AS role,
  left(split_part(u.email, '@', 1), 1) || '***@' || split_part(u.email, '@', 2) AS email_masked
FROM users u JOIN roles r ON r.id = u.role_id;

COMMIT;
