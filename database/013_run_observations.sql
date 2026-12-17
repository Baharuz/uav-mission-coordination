BEGIN;

ALTER TABLE telemetry ADD COLUMN IF NOT EXISTS horizontal_uncertainty_m double precision,
  ADD COLUMN IF NOT EXISTS uncertainty_received_at timestamptz,
  ADD COLUMN IF NOT EXISTS uncertainty_source text;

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
  n.mav_system_id, n.mission_frame_id, n.mission_north_m, n.mission_east_m, n.mission_down_m,
  n.horizontal_uncertainty_m, n.uncertainty_received_at, n.uncertainty_source
FROM drones d
LEFT JOIN LATERAL (
  SELECT t.* FROM telemetry t
  WHERE t.drone_id = d.id AND t.measurement_timestamp IS NOT NULL
  ORDER BY t.recorded_at DESC, t.id DESC LIMIT 1
) n ON true;

CREATE TABLE IF NOT EXISTS mission_handoff_history (
  mission_id bigint NOT NULL REFERENCES missions(id),
  version integer NOT NULL CHECK (version > 0),
  previous_owner bigint NOT NULL REFERENCES drones(id),
  new_owner bigint NOT NULL REFERENCES drones(id),
  recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  accepted_at timestamptz,
  lease_expires_at timestamptz,
  outcome text NOT NULL CHECK (outcome IN ('accepted', 'failed')),
  error_reason text,
  method text NOT NULL CHECK (length(trim(method)) > 0),
  decision_reason text NOT NULL CHECK (length(trim(decision_reason)) > 0),
  observations jsonb NOT NULL,
  PRIMARY KEY (mission_id, version),
  CHECK (previous_owner <> new_owner),
  CHECK ((outcome = 'accepted' AND accepted_at IS NOT NULL AND lease_expires_at > accepted_at
          AND lease_expires_at IS NOT NULL AND error_reason IS NULL)
         OR (outcome = 'failed' AND accepted_at IS NULL AND error_reason IS NOT NULL))
);

GRANT SELECT, INSERT ON mission_handoff_history TO uav_app;
GRANT SELECT ON mission_handoff_history TO uav_viewer;

COMMIT;
