BEGIN;

-- Optional SITL coordination extension. One authority row per unvisited cell.
CREATE TABLE IF NOT EXISTS sitl_cell_authority (
  mission_id bigint NOT NULL,
  cell_row integer NOT NULL,
  cell_column integer NOT NULL,
  owner_id bigint NOT NULL,
  version integer NOT NULL CHECK (version > 0),
  accepted_at timestamptz NOT NULL,
  lease_expires_at timestamptz NOT NULL CHECK (lease_expires_at > accepted_at),
  released_at timestamptz CHECK (released_at >= accepted_at),
  PRIMARY KEY (mission_id, cell_row, cell_column),
  FOREIGN KEY (mission_id, cell_row, cell_column)
    REFERENCES sitl_mission_cells(mission_id, cell_row, cell_column) ON DELETE CASCADE,
  FOREIGN KEY (mission_id, owner_id) REFERENCES sitl_mission_runs(mission_id, drone_id)
);

CREATE TABLE IF NOT EXISTS sitl_cell_authority_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  mission_id bigint NOT NULL,
  cell_row integer NOT NULL,
  cell_column integer NOT NULL,
  action text NOT NULL CHECK (action IN ('accept', 'release')),
  requested_owner bigint NOT NULL,
  expected_version integer NOT NULL,
  previous_owner bigint NOT NULL,
  previous_version integer NOT NULL,
  resulting_owner bigint NOT NULL,
  resulting_version integer NOT NULL,
  recorded_at timestamptz NOT NULL,
  lease_expires_at timestamptz NOT NULL,
  outcome text NOT NULL CHECK (outcome IN ('accepted', 'rejected')),
  reason text NOT NULL,
  FOREIGN KEY (mission_id, cell_row, cell_column)
    REFERENCES sitl_cell_authority(mission_id, cell_row, cell_column) ON DELETE CASCADE
);

CREATE OR REPLACE FUNCTION release_sitl_cell_authority(
  p_mission bigint, p_row integer, p_column integer, p_owner bigint, p_version integer
) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
  current_lease public.sitl_cell_authority%ROWTYPE;
  now_at timestamptz;
  result text;
BEGIN
  SELECT * INTO STRICT current_lease FROM public.sitl_cell_authority
  WHERE mission_id = p_mission AND cell_row = p_row AND cell_column = p_column
  FOR UPDATE;
  now_at := clock_timestamp();

  IF current_lease.version <> p_version THEN result := 'stale_version';
  ELSIF current_lease.owner_id <> p_owner THEN result := 'wrong_owner';
  ELSIF current_lease.released_at IS NOT NULL THEN result := 'already_released';
  ELSIF current_lease.lease_expires_at <= now_at THEN result := 'lease_expired';
  ELSE
    UPDATE public.sitl_cell_authority SET released_at = now_at
    WHERE mission_id = p_mission AND cell_row = p_row AND cell_column = p_column;
    result := 'released';
  END IF;

  INSERT INTO public.sitl_cell_authority_events
    (mission_id, cell_row, cell_column, action, requested_owner, expected_version,
     previous_owner, previous_version, resulting_owner, resulting_version,
     recorded_at, lease_expires_at, outcome, reason)
  VALUES (p_mission, p_row, p_column, 'release', p_owner, p_version,
          current_lease.owner_id, current_lease.version, current_lease.owner_id,
          current_lease.version, now_at, current_lease.lease_expires_at,
          CASE WHEN result = 'released' THEN 'accepted' ELSE 'rejected' END, result);
  RETURN result;
END;
$$;

CREATE OR REPLACE FUNCTION accept_sitl_cell_authority(
  p_mission bigint, p_row integer, p_column integer, p_candidate bigint,
  p_version integer, p_accept_deadline timestamptz, p_lease_duration interval
) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
  current_lease public.sitl_cell_authority%ROWTYPE;
  next_lease public.sitl_cell_authority%ROWTYPE;
  now_at timestamptz;
  result text;
BEGIN
  SELECT * INTO STRICT current_lease FROM public.sitl_cell_authority
  WHERE mission_id = p_mission AND cell_row = p_row AND cell_column = p_column
  FOR UPDATE;
  now_at := clock_timestamp();
  next_lease := current_lease;

  IF current_lease.version <> p_version THEN result := 'stale_version';
  ELSIF p_accept_deadline IS NULL OR now_at > p_accept_deadline THEN result := 'acceptance_deadline_expired';
  ELSIF p_lease_duration IS NULL OR p_lease_duration <= interval '0 seconds' THEN result := 'invalid_duration';
  ELSIF current_lease.released_at IS NULL AND now_at < current_lease.lease_expires_at THEN
    result := 'previous_authority_active';
  ELSIF p_candidate = current_lease.owner_id THEN result := 'same_owner';
  ELSIF NOT EXISTS (
    SELECT FROM public.sitl_mission_runs WHERE mission_id = p_mission AND drone_id = p_candidate
  ) THEN result := 'candidate_not_assigned';
  ELSIF EXISTS (
    SELECT FROM public.sitl_mission_cells
    WHERE mission_id = p_mission AND cell_row = p_row AND cell_column = p_column AND visited_at IS NOT NULL
  ) THEN result := 'cell_already_visited';
  ELSE
    UPDATE public.sitl_cell_authority
    SET owner_id = p_candidate, version = version + 1, accepted_at = now_at,
        lease_expires_at = now_at + p_lease_duration, released_at = NULL
    WHERE mission_id = p_mission AND cell_row = p_row AND cell_column = p_column
    RETURNING * INTO next_lease;
    result := 'accepted';
  END IF;

  INSERT INTO public.sitl_cell_authority_events
    (mission_id, cell_row, cell_column, action, requested_owner, expected_version,
     previous_owner, previous_version, resulting_owner, resulting_version,
     recorded_at, lease_expires_at, outcome, reason)
  VALUES (p_mission, p_row, p_column, 'accept', p_candidate, p_version,
          current_lease.owner_id, current_lease.version, next_lease.owner_id,
          next_lease.version, now_at, next_lease.lease_expires_at,
          CASE WHEN result = 'accepted' THEN 'accepted' ELSE 'rejected' END, result);
  RETURN result;
END;
$$;

REVOKE ALL ON FUNCTION release_sitl_cell_authority(bigint, integer, integer, bigint, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION accept_sitl_cell_authority(bigint, integer, integer, bigint, integer, timestamptz, interval) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION release_sitl_cell_authority(bigint, integer, integer, bigint, integer) TO uav_app;
GRANT EXECUTE ON FUNCTION accept_sitl_cell_authority(bigint, integer, integer, bigint, integer, timestamptz, interval) TO uav_app;
GRANT SELECT ON sitl_cell_authority, sitl_cell_authority_events TO uav_app, uav_viewer;

COMMIT;
