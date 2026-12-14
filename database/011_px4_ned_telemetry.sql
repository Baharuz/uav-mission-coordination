BEGIN;

ALTER TABLE telemetry
  ALTER COLUMN altitude_m DROP NOT NULL,
  ADD COLUMN IF NOT EXISTS north_m double precision,
  ADD COLUMN IF NOT EXISTS east_m double precision,
  ADD COLUMN IF NOT EXISTS down_m double precision,
  ADD COLUMN IF NOT EXISTS coordinate_frame text,
  ADD COLUMN IF NOT EXISTS frame_id text,
  ADD COLUMN IF NOT EXISTS measurement_timestamp timestamptz,
  ADD COLUMN IF NOT EXISTS position_valid boolean,
  ADD COLUMN IF NOT EXISTS mav_system_id smallint CHECK (mav_system_id BETWEEN 1 AND 255),
  ADD COLUMN IF NOT EXISTS mission_frame_id text,
  ADD COLUMN IF NOT EXISTS mission_north_m double precision,
  ADD COLUMN IF NOT EXISTS mission_east_m double precision,
  ADD COLUMN IF NOT EXISTS mission_down_m double precision;

CREATE INDEX IF NOT EXISTS idx_telemetry_latest_ned
  ON telemetry (drone_id, recorded_at DESC, id DESC)
  WHERE measurement_timestamp IS NOT NULL;

CREATE OR REPLACE VIEW v_latest_telemetry AS
SELECT DISTINCT ON (t.drone_id) t.drone_id, t.mission_id, t.recorded_at,
  t.latitude, t.longitude, t.altitude_m, t.battery_percent,
  t.north_m, t.east_m, t.down_m, t.coordinate_frame, t.frame_id,
  t.measurement_timestamp, t.position_valid, t.mav_system_id,
  t.mission_frame_id, t.mission_north_m, t.mission_east_m, t.mission_down_m
FROM telemetry t ORDER BY t.drone_id, t.recorded_at DESC, t.id DESC;

CREATE OR REPLACE VIEW v_fleet_status AS
SELECT d.id, d.serial_number, d.name, d.model, d.status, d.battery_percent,
  drone_is_available(d.id) AS available,
  d.px4_connected, d.px4_in_air, d.px4_last_seen,
  n.north_m, n.east_m, n.down_m, n.coordinate_frame, n.frame_id,
  n.measurement_timestamp,
  CASE WHEN n.measurement_timestamp IS NOT NULL THEN COALESCE(
    n.position_valid AND d.px4_connected
    AND n.measurement_timestamp > now() - interval '6 seconds', false)
  END AS position_valid,
  n.mav_system_id, n.mission_frame_id, n.mission_north_m, n.mission_east_m, n.mission_down_m
FROM drones d
LEFT JOIN LATERAL (
  SELECT t.* FROM telemetry t
  WHERE t.drone_id = d.id AND t.measurement_timestamp IS NOT NULL
  ORDER BY t.recorded_at DESC, t.id DESC LIMIT 1
) n ON true;

COMMIT;
