BEGIN;

ALTER TABLE sitl_mission_runs ADD COLUMN IF NOT EXISTS mission_frame_id text;
ALTER TABLE sitl_mission_cells
  ALTER COLUMN latitude DROP NOT NULL,
  ALTER COLUMN longitude DROP NOT NULL;

COMMIT;
