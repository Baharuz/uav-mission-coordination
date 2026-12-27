class DashboardRepository {
  constructor(db) {
    this.db = db;
  }

  async fleet() {
    const { rows } = await this.db.query(
      `SELECT f.*, d.created_at, t.latitude, t.longitude, t.altitude_m,
         t.mission_id AS latest_mission_id, t.recorded_at AS last_seen,
         (to_jsonb(f)->>'px4_in_air')::boolean AS in_air,
         CASE WHEN to_jsonb(f)->>'px4_connected' IS NOT NULL THEN
           (to_jsonb(f)->>'px4_connected')::boolean AND
           COALESCE((to_jsonb(f)->>'px4_last_seen')::timestamptz > now() - interval '6 seconds', false)
         END AS connected,
         active.id AS active_mission_id, active.name AS active_mission_name
       FROM v_fleet_status f JOIN drones d ON d.id = f.id
       LEFT JOIN v_latest_telemetry t ON t.drone_id = f.id
       LEFT JOIN LATERAL (
         SELECT m.id, m.name FROM mission_assignments a JOIN missions m ON m.id = a.mission_id
         WHERE a.drone_id = f.id AND m.status = 'active'
         ORDER BY m.started_at DESC NULLS LAST, m.id DESC LIMIT 1
       ) active ON true ORDER BY f.id`);
    return rows;
  }

  async droneTelemetry(id, limit) {
    const [drone, telemetry, assignments] = await Promise.all([
      this.db.query(
        'SELECT f.*, d.created_at FROM v_fleet_status f JOIN drones d ON d.id = f.id WHERE f.id = $1', [id]),
      this.db.query(
        `SELECT t.id, t.drone_id, t.mission_id, m.name AS mission_name,
           t.recorded_at, t.latitude, t.longitude, t.altitude_m, t.battery_percent,
           t.north_m, t.east_m, t.down_m, t.measurement_timestamp, t.position_valid,
           t.horizontal_uncertainty_m, t.uncertainty_received_at, t.uncertainty_source
         FROM telemetry t LEFT JOIN missions m ON m.id = t.mission_id
         WHERE t.drone_id = $1 ORDER BY t.recorded_at DESC, t.id DESC LIMIT $2`, [id, limit]),
      this.db.query(
        `SELECT a.mission_id, m.name AS mission_name, m.status AS mission_status,
           a.operator_id, u.display_name AS operator_name, a.assigned_at
         FROM mission_assignments a JOIN missions m ON m.id = a.mission_id
         JOIN users u ON u.id = a.operator_id
         WHERE a.drone_id = $1 ORDER BY a.assigned_at DESC LIMIT 20`, [id])
    ]);
    return drone.rows[0] && { drone: drone.rows[0], telemetry: telemetry.rows, assignments: assignments.rows };
  }

  async alerts(status = 'open', severity = null) {
    const { rows } = await this.db.query(
      `SELECT a.id, a.drone_id, d.name AS drone_name, d.serial_number AS drone_serial,
         a.mission_id, m.name AS mission_name, a.severity, a.message, a.raised_at, a.resolved_at
       FROM alerts a JOIN drones d ON d.id = a.drone_id LEFT JOIN missions m ON m.id = a.mission_id
       WHERE ($1 = 'all' OR (a.resolved_at IS NULL) = ($1 = 'open'))
         AND ($2::text IS NULL OR a.severity = $2)
       ORDER BY a.raised_at DESC, a.id DESC LIMIT 100`, [status, severity]);
    return rows;
  }

  async resolveAlert(id) {
    const { rows } = await this.db.query(
      `UPDATE alerts SET resolved_at = GREATEST(now(), raised_at)
       WHERE id = $1 AND resolved_at IS NULL RETURNING *`, [id]);
    return rows[0];
  }

  async alertExists(id) {
    const { rowCount } = await this.db.query('SELECT 1 FROM alerts WHERE id = $1', [id]);
    return rowCount > 0;
  }

  async operators() {
    const { rows } = await this.db.query(
      `SELECT u.id, u.display_name, r.name AS role FROM users u JOIN roles r ON r.id = u.role_id
       WHERE r.name IN ('operator', 'admin') ORDER BY (r.name = 'operator') DESC, u.id`);
    return rows;
  }

  async checkConnection() {
    await this.db.query('SELECT 1');
  }

  async users() {
    const { rows } = await this.db.query('SELECT * FROM v_users_masked ORDER BY id');
    return rows;
  }
}

module.exports = DashboardRepository;
