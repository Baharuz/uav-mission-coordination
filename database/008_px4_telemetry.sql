BEGIN;

ALTER TABLE drones
  ADD COLUMN IF NOT EXISTS px4_connected boolean,
  ADD COLUMN IF NOT EXISTS px4_in_air boolean,
  ADD COLUMN IF NOT EXISTS px4_last_seen timestamptz;

CREATE OR REPLACE VIEW v_fleet_status AS
SELECT d.id, d.serial_number, d.name, d.model, d.status, d.battery_percent,
  drone_is_available(d.id) AS available,
  d.px4_connected, d.px4_in_air, d.px4_last_seen
FROM drones d;

COMMIT;
