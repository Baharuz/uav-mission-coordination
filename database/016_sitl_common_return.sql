BEGIN;

-- Optional SITL acceptance records. One common return event per mission.
CREATE TABLE IF NOT EXISTS sitl_common_return_event (
  mission_id bigint PRIMARY KEY REFERENCES missions(id),
  issued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  reason text NOT NULL CHECK (length(trim(reason)) > 0)
);

CREATE TABLE IF NOT EXISTS sitl_return_outcomes (
  mission_id bigint NOT NULL,
  drone_id bigint NOT NULL,
  classification text NOT NULL CHECK (classification IN (
    'early_return','common_return','energy_depleted','return_incomplete')),
  return_started_at timestamptz,
  landed_at timestamptz,
  remaining_battery_pct double precision CHECK (
    remaining_battery_pct IS NULL OR remaining_battery_pct BETWEEN 0 AND 100),
  battery_received_at timestamptz,
  recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  error_reason text,
  PRIMARY KEY (mission_id, drone_id),
  FOREIGN KEY (mission_id, drone_id)
    REFERENCES sitl_mission_runs(mission_id, drone_id) ON DELETE CASCADE
);

GRANT SELECT, INSERT ON sitl_common_return_event, sitl_return_outcomes TO uav_app;
GRANT SELECT ON sitl_common_return_event, sitl_return_outcomes TO uav_viewer;

COMMIT;
