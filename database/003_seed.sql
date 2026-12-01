INSERT INTO roles(name) VALUES ('admin'), ('operator'), ('viewer') ON CONFLICT DO NOTHING;

INSERT INTO users(role_id, email, display_name)
SELECT id, 'admin@example.test', 'Demo Admin' FROM roles WHERE name = 'admin'
ON CONFLICT (email) DO NOTHING;
INSERT INTO users(role_id, email, display_name)
SELECT id, 'pilot@example.test', 'Demo Operator' FROM roles WHERE name = 'operator'
ON CONFLICT (email) DO NOTHING;

INSERT INTO drones(serial_number, name, model, status, battery_percent) VALUES
  ('UAV-001', 'UAV-01', 'Quadcopter', 'active', 85),
  ('UAV-002', 'UAV-02', 'Quadcopter', 'idle', 62),
  ('UAV-003', 'UAV-03', 'Fixed Wing', 'idle', 94)
ON CONFLICT (serial_number) DO NOTHING;

INSERT INTO missions(name, status, created_by, started_at)
SELECT 'North sector survey', 'active', id, now() - interval '25 minutes'
FROM users WHERE email = 'admin@example.test'
AND NOT EXISTS (SELECT 1 FROM missions WHERE name = 'North sector survey');

INSERT INTO mission_assignments(mission_id, drone_id, operator_id)
SELECT m.id, d.id, u.id FROM missions m, drones d, users u
WHERE m.name = 'North sector survey' AND d.serial_number = 'UAV-001'
AND u.email = 'pilot@example.test' ON CONFLICT DO NOTHING;

INSERT INTO waypoints(mission_id, sequence_no, latitude, longitude, target_altitude_m)
SELECT m.id, v.seq, v.lat, v.lon, 120 FROM missions m
CROSS JOIN (VALUES (1, 41.008200::numeric, 28.978400::numeric),
                   (2, 41.010000::numeric, 28.982000::numeric)) v(seq,lat,lon)
WHERE m.name = 'North sector survey' ON CONFLICT DO NOTHING;

INSERT INTO telemetry(drone_id, mission_id, latitude, longitude, altitude_m, battery_percent)
SELECT d.id, m.id, 41.008200, 28.978400, 120, 85
FROM drones d JOIN missions m ON m.name = 'North sector survey'
WHERE d.serial_number = 'UAV-001'
AND NOT EXISTS (SELECT 1 FROM telemetry WHERE drone_id = d.id);

INSERT INTO alerts(drone_id, mission_id, severity, message)
SELECT d.id, m.id, 'info', 'Mission started'
FROM drones d JOIN missions m ON m.name = 'North sector survey'
WHERE d.serial_number = 'UAV-001'
AND NOT EXISTS (SELECT 1 FROM alerts WHERE drone_id = d.id AND message = 'Mission started');
