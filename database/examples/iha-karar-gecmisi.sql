-- Her devir kararı için, karar anında saklanan araç ölçümlerini getirir.
-- Zamanlar UTC, NED ve belirsizlik metre, pil yüzde.
SELECT h.mission_id AS run_id,
       h.version,
       o.serial_number AS vehicle,
       h.recorded_at AS decision_time,
       o.measurement_timestamp,
       CASE WHEN o.mission_frame_id IS NOT NULL THEN o.mission_north_m ELSE o.north_m END AS north_m,
       CASE WHEN o.mission_frame_id IS NOT NULL THEN o.mission_east_m ELSE o.east_m END AS east_m,
       CASE WHEN o.mission_frame_id IS NOT NULL THEN o.mission_down_m ELSE o.down_m END AS down_m,
       COALESCE(o.mission_frame_id, o.frame_id) AS frame_id,
       o.horizontal_uncertainty_m,
       o.uncertainty_received_at,
       o.battery_percent,
       h.method,
       h.decision_reason,
       h.outcome,
       ARRAY(
         SELECT DISTINCT flag
         FROM unnest(
           COALESCE(o.missing, ARRAY[]::text[]) ||
           ARRAY_REMOVE(ARRAY[
             CASE WHEN o.drone_id IS NULL THEN 'vehicle_missing' END,
             CASE WHEN o.measurement_timestamp IS NULL THEN 'measurement_time_missing' END,
             CASE WHEN o.mission_frame_id IS NOT NULL AND
                       (o.mission_north_m IS NULL OR o.mission_east_m IS NULL OR o.mission_down_m IS NULL)
                  THEN 'position_missing'
                  WHEN o.mission_frame_id IS NULL AND
                       (o.north_m IS NULL OR o.east_m IS NULL OR o.down_m IS NULL)
                  THEN 'position_missing' END,
             CASE WHEN COALESCE(o.mission_frame_id, o.frame_id) IS NULL THEN 'frame_missing' END,
             CASE WHEN o.horizontal_uncertainty_m IS NULL THEN 'uncertainty_missing' END,
             CASE WHEN o.uncertainty_received_at IS NULL THEN 'uncertainty_time_missing' END,
             CASE WHEN o.battery_percent IS NULL THEN 'battery_missing' END
           ], NULL)
         ) AS flags(flag)
         ORDER BY flag
       ) AS missing_measurements
FROM mission_handoff_history h
LEFT JOIN LATERAL jsonb_to_recordset(h.observations) AS o(
  drone_id bigint, serial_number text, measurement_timestamp timestamptz,
  north_m double precision, east_m double precision, down_m double precision,
  frame_id text, mission_frame_id text,
  mission_north_m double precision, mission_east_m double precision, mission_down_m double precision,
  horizontal_uncertainty_m double precision, uncertainty_received_at timestamptz,
  battery_percent integer, missing text[]
) ON true
ORDER BY h.mission_id, h.version, o.serial_number;
