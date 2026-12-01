-- Applied transactionally by migrate.sql; preserves the existing drones table/data.
CREATE TABLE users (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL CHECK (btrim(full_name) <> ''),
    email VARCHAR(254) NOT NULL UNIQUE CHECK (btrim(email) <> ''),
    role VARCHAR(20) NOT NULL DEFAULT 'operator' CHECK (role IN ('admin', 'operator', 'viewer')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX users_email_lower_uq ON users (lower(email));

CREATE TABLE missions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(150) NOT NULL CHECK (btrim(name) <> ''),
    description TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'running', 'completed', 'cancelled', 'failed')),
    priority SMALLINT NOT NULL DEFAULT 3 CHECK (priority BETWEEN 1 AND 5),
    created_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    CHECK (completed_at IS NULL OR (started_at IS NOT NULL AND completed_at >= started_at))
);

CREATE TABLE mission_cells (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mission_id BIGINT NOT NULL REFERENCES missions(id) ON DELETE RESTRICT,
    cell_code VARCHAR(80) NOT NULL CHECK (btrim(cell_code) <> ''),
    local_x DOUBLE PRECISION NOT NULL CHECK (local_x > '-Infinity'::float8 AND local_x < 'Infinity'::float8),
    local_y DOUBLE PRECISION NOT NULL CHECK (local_y > '-Infinity'::float8 AND local_y < 'Infinity'::float8),
    status VARCHAR(20) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'blocked')),
    last_completed_at TIMESTAMPTZ,
    UNIQUE (mission_id, cell_code),
    CHECK (status <> 'completed' OR last_completed_at IS NOT NULL)
);

CREATE TABLE mission_assignments (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mission_id BIGINT NOT NULL REFERENCES missions(id) ON DELETE RESTRICT,
    drone_id INTEGER NOT NULL REFERENCES drones(id) ON DELETE RESTRICT,
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'active', 'released', 'expired', 'rejected', 'completed')),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    accepted_at TIMESTAMPTZ,
    lease_expires_at TIMESTAMPTZ NOT NULL,
    ended_at TIMESTAMPTZ,
    UNIQUE (id, mission_id),
    UNIQUE (id, drone_id),
    CHECK (lease_expires_at > assigned_at),
    CHECK (accepted_at IS NULL OR accepted_at >= assigned_at),
    CHECK (accepted_at IS NULL OR accepted_at < lease_expires_at),
    CHECK (ended_at IS NULL OR ended_at >= assigned_at),
    CHECK (status <> 'active' OR (accepted_at IS NOT NULL AND ended_at IS NULL)),
    CHECK (status NOT IN ('released', 'expired', 'rejected', 'completed') OR ended_at IS NOT NULL)
);
-- Each mission is an independently assignable work unit. Different missions can run concurrently.
CREATE UNIQUE INDEX assignments_one_active_mission_uq ON mission_assignments (mission_id) WHERE status = 'active';
CREATE UNIQUE INDEX assignments_one_active_drone_uq ON mission_assignments (drone_id) WHERE status = 'active';
CREATE INDEX assignments_drone_history_idx ON mission_assignments (drone_id, assigned_at DESC);
CREATE INDEX assignments_mission_history_idx ON mission_assignments (mission_id, assigned_at DESC);

CREATE TABLE telemetry_records (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    drone_id INTEGER NOT NULL REFERENCES drones(id) ON DELETE RESTRICT,
    assignment_id BIGINT,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    battery NUMERIC(5,2) NOT NULL CHECK (battery BETWEEN 0 AND 100),
    local_x DOUBLE PRECISION NOT NULL CHECK (local_x > '-Infinity'::float8 AND local_x < 'Infinity'::float8),
    local_y DOUBLE PRECISION NOT NULL CHECK (local_y > '-Infinity'::float8 AND local_y < 'Infinity'::float8),
    altitude NUMERIC(10,2) NOT NULL CHECK (altitude >= 0 AND altitude < 'Infinity'::numeric),
    FOREIGN KEY (assignment_id, drone_id) REFERENCES mission_assignments(id, drone_id) ON DELETE RESTRICT
);
CREATE INDEX telemetry_drone_time_idx ON telemetry_records (drone_id, recorded_at DESC, id DESC);
CREATE INDEX telemetry_assignment_idx ON telemetry_records (assignment_id) WHERE assignment_id IS NOT NULL;

CREATE TABLE handover_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mission_id BIGINT NOT NULL REFERENCES missions(id) ON DELETE RESTRICT,
    from_assignment_id BIGINT NOT NULL,
    to_assignment_id BIGINT,
    reason VARCHAR(30) NOT NULL CHECK (reason IN ('low_battery', 'connection_lost', 'fault', 'manual')),
    status VARCHAR(20) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'failed', 'cancelled')),
    failure_reason TEXT,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMPTZ,
    FOREIGN KEY (from_assignment_id, mission_id) REFERENCES mission_assignments(id, mission_id) ON DELETE RESTRICT,
    FOREIGN KEY (to_assignment_id, mission_id) REFERENCES mission_assignments(id, mission_id) ON DELETE RESTRICT,
    CHECK (to_assignment_id IS NULL OR to_assignment_id <> from_assignment_id),
    CHECK (completed_at IS NULL OR completed_at >= requested_at),
    CHECK (status <> 'completed' OR (to_assignment_id IS NOT NULL AND completed_at IS NOT NULL)),
    CHECK (status <> 'failed' OR (failure_reason IS NOT NULL AND btrim(failure_reason) <> ''))
);
CREATE INDEX handovers_mission_time_idx ON handover_events (mission_id, requested_at DESC);
CREATE INDEX handovers_from_idx ON handover_events (from_assignment_id);
CREATE INDEX handovers_to_idx ON handover_events (to_assignment_id) WHERE to_assignment_id IS NOT NULL;

CREATE TABLE energy_evaluations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    drone_id INTEGER NOT NULL REFERENCES drones(id) ON DELETE RESTRICT,
    assignment_id BIGINT,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    method VARCHAR(30) NOT NULL CHECK (method IN ('fixed_threshold', 'route_uncertainty')),
    battery_percent NUMERIC(5,2) NOT NULL CHECK (battery_percent BETWEEN 0 AND 100),
    estimated_return_percent NUMERIC(5,2) CHECK (estimated_return_percent BETWEEN 0 AND 100),
    safety_margin_percent NUMERIC(5,2) CHECK (safety_margin_percent BETWEEN 0 AND 100),
    decision VARCHAR(20) NOT NULL CHECK (decision IN ('continue', 'return', 'emergency')),
    FOREIGN KEY (assignment_id, drone_id) REFERENCES mission_assignments(id, drone_id) ON DELETE RESTRICT,
    CHECK (method <> 'route_uncertainty' OR (estimated_return_percent IS NOT NULL AND safety_margin_percent IS NOT NULL))
);
CREATE INDEX energy_drone_time_idx ON energy_evaluations (drone_id, evaluated_at DESC);
CREATE INDEX energy_assignment_idx ON energy_evaluations (assignment_id) WHERE assignment_id IS NOT NULL;
CREATE INDEX missions_created_by_idx ON missions (created_by);
CREATE INDEX missions_status_idx ON missions (status, priority);
