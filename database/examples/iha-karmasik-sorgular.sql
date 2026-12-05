-- 1. Filo ve her İHA'nın son telemetri ölçümü.
-- LEFT JOIN sayesinde henüz ölçümü olmayan İHA'lar da listelenir.
WITH latest_telemetry AS (
    SELECT DISTINCT ON (drone_id)
        drone_id, recorded_at, altitude_m, battery_percent
    FROM telemetry
    ORDER BY drone_id, recorded_at DESC, id DESC
)
SELECT d.serial_number, d.name, d.status,
       d.battery_percent AS fleet_battery_percent,
       t.battery_percent AS measured_battery_percent,
       t.altitude_m, t.recorded_at AS last_seen
FROM drones AS d
LEFT JOIN latest_telemetry AS t ON t.drone_id = d.id
ORDER BY d.serial_number;

-- 2. Görev başına atanmış İHA ve rota noktası sayıları.
-- İki ilişki ayrı ayrı gruplanır. Böylece JOIN satırları çoğaltmaz.
WITH drone_counts AS (
    SELECT mission_id, count(DISTINCT drone_id) AS drone_count
    FROM mission_assignments
    GROUP BY mission_id
), waypoint_counts AS (
    SELECT mission_id, count(*) AS waypoint_count
    FROM waypoints
    GROUP BY mission_id
)
SELECT m.id AS mission_id, m.name AS mission_name, m.status,
       COALESCE(d.drone_count, 0) AS drone_count,
       COALESCE(w.waypoint_count, 0) AS waypoint_count
FROM missions AS m
LEFT JOIN drone_counts AS d ON d.mission_id = m.id
LEFT JOIN waypoint_counts AS w ON w.mission_id = m.id
ORDER BY m.id;
