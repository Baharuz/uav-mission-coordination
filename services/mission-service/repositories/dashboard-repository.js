class DashboardRepository {
  constructor(db) {
    this.db = db;
  }

  async fleet() {
    const { rows } = await this.db.query(
      `SELECT f.*, t.altitude_m, t.recorded_at AS last_seen
       FROM v_fleet_status f LEFT JOIN v_latest_telemetry t ON t.drone_id = f.id
       ORDER BY f.id`);
    return rows;
  }

  async alerts() {
    const { rows } = await this.db.query('SELECT * FROM v_open_alerts ORDER BY raised_at DESC LIMIT 100');
    return rows;
  }

  async users() {
    const { rows } = await this.db.query('SELECT * FROM v_users_masked ORDER BY id');
    return rows;
  }
}

module.exports = DashboardRepository;
