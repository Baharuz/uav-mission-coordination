BEGIN;

ALTER TABLE drones
  ADD COLUMN IF NOT EXISTS px4_connected boolean,
  ADD COLUMN IF NOT EXISTS px4_in_air boolean,
  ADD COLUMN IF NOT EXISTS px4_last_seen timestamptz;

COMMIT;
