BEGIN;

-- Tolerate local databases that applied the same grid tables under the draft 009 name.

CREATE TABLE IF NOT EXISTS sitl_mission_runs (
  mission_id bigint NOT NULL,
  drone_id bigint NOT NULL,
  altitude_m integer NOT NULL CHECK (altitude_m BETWEEN 5 AND 25),
  state text NOT NULL DEFAULT 'pending'
    CHECK (state IN ('pending', 'taking_off', 'surveying', 'returning', 'landed', 'interrupted')),
  updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (mission_id, drone_id),
  FOREIGN KEY (mission_id, drone_id) REFERENCES mission_assignments(mission_id, drone_id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS sitl_one_flight_per_drone_idx ON sitl_mission_runs(drone_id)
WHERE state IN ('taking_off', 'surveying', 'returning');

CREATE TABLE IF NOT EXISTS sitl_mission_cells (
  mission_id bigint NOT NULL,
  cell_row integer NOT NULL CHECK (cell_row > 0),
  cell_column integer NOT NULL CHECK (cell_column > 0),
  drone_id bigint NOT NULL,
  visit_order integer NOT NULL CHECK (visit_order > 0),
  north_m numeric(7,2) NOT NULL,
  east_m numeric(7,2) NOT NULL,
  latitude numeric(10,7) NOT NULL CHECK (latitude BETWEEN -90 AND 90),
  longitude numeric(10,7) NOT NULL CHECK (longitude BETWEEN -180 AND 180),
  visited_at timestamptz,
  PRIMARY KEY (mission_id, cell_row, cell_column),
  UNIQUE (mission_id, drone_id, visit_order),
  FOREIGN KEY (mission_id, drone_id) REFERENCES sitl_mission_runs(mission_id, drone_id) ON DELETE CASCADE
);

GRANT SELECT, INSERT ON sitl_mission_runs, sitl_mission_cells TO uav_app;
GRANT UPDATE (state, updated_at) ON sitl_mission_runs TO uav_app;
GRANT UPDATE (visited_at) ON sitl_mission_cells TO uav_app;
GRANT SELECT ON sitl_mission_runs, sitl_mission_cells TO uav_viewer;
COMMIT;
