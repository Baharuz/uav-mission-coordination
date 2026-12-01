BEGIN;

CREATE TABLE roles (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name text NOT NULL UNIQUE CHECK (name IN ('admin', 'operator', 'viewer'))
);

CREATE TABLE users (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  role_id bigint NOT NULL REFERENCES roles(id),
  email text NOT NULL UNIQUE CHECK (position('@' IN email) > 1),
  display_name text NOT NULL CHECK (length(trim(display_name)) > 0),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE drones (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  serial_number text NOT NULL UNIQUE,
  name text NOT NULL,
  model text NOT NULL,
  status text NOT NULL DEFAULT 'idle' CHECK (status IN ('idle', 'active', 'maintenance')),
  battery_percent integer NOT NULL DEFAULT 100 CHECK (battery_percent BETWEEN 0 AND 100),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE missions (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name text NOT NULL CHECK (length(trim(name)) > 0),
  status text NOT NULL DEFAULT 'planned' CHECK (status IN ('planned', 'active', 'completed', 'cancelled')),
  created_by bigint NOT NULL REFERENCES users(id),
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (completed_at IS NULL OR (started_at IS NOT NULL AND completed_at >= started_at))
);

CREATE TABLE mission_assignments (
  mission_id bigint NOT NULL REFERENCES missions(id) ON DELETE CASCADE,
  drone_id bigint NOT NULL REFERENCES drones(id),
  operator_id bigint NOT NULL REFERENCES users(id),
  assigned_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (mission_id, drone_id)
);

CREATE TABLE waypoints (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  mission_id bigint NOT NULL REFERENCES missions(id) ON DELETE CASCADE,
  sequence_no integer NOT NULL CHECK (sequence_no > 0),
  latitude numeric(9,6) NOT NULL CHECK (latitude BETWEEN -90 AND 90),
  longitude numeric(9,6) NOT NULL CHECK (longitude BETWEEN -180 AND 180),
  target_altitude_m numeric(8,2) NOT NULL CHECK (target_altitude_m >= 0),
  UNIQUE (mission_id, sequence_no)
);

CREATE TABLE telemetry (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  drone_id bigint NOT NULL REFERENCES drones(id),
  mission_id bigint REFERENCES missions(id),
  recorded_at timestamptz NOT NULL DEFAULT now(),
  latitude numeric(9,6) CHECK (latitude BETWEEN -90 AND 90),
  longitude numeric(9,6) CHECK (longitude BETWEEN -180 AND 180),
  altitude_m numeric(8,2) NOT NULL CHECK (altitude_m >= 0),
  battery_percent integer NOT NULL CHECK (battery_percent BETWEEN 0 AND 100)
);

CREATE TABLE alerts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  drone_id bigint NOT NULL REFERENCES drones(id),
  mission_id bigint REFERENCES missions(id),
  severity text NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
  message text NOT NULL CHECK (length(trim(message)) > 0),
  raised_at timestamptz NOT NULL DEFAULT now(),
  resolved_at timestamptz CHECK (resolved_at IS NULL OR resolved_at >= raised_at)
);

CREATE INDEX missions_status_created_idx ON missions (status, created_at DESC);
CREATE INDEX assignments_drone_idx ON mission_assignments (drone_id);
CREATE INDEX telemetry_drone_time_idx ON telemetry (drone_id, recorded_at DESC);
CREATE INDEX telemetry_mission_time_idx ON telemetry (mission_id, recorded_at DESC);
CREATE INDEX alerts_open_idx ON alerts (raised_at DESC) WHERE resolved_at IS NULL;

COMMIT;
