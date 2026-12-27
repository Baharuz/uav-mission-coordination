class TelemetryRepository {
  constructor(pool) {
    this.pool = pool;
  }

  async record({ id, battery, altitude }) {
    const client = await this.pool.connect();
    try {
      await client.query('BEGIN');
      const drone = await client.query('SELECT id FROM drones WHERE id = $1 FOR NO KEY UPDATE', [id]);
      if (!drone.rowCount) {
        await client.query('ROLLBACK');
        return false;
      }
      await client.query(
        `INSERT INTO telemetry(drone_id, mission_id, recorded_at, altitude_m, battery_percent)
         VALUES ($1, (
           SELECT m.id FROM mission_assignments a JOIN missions m ON m.id = a.mission_id
           WHERE a.drone_id = $1 AND m.status = 'active' ORDER BY m.id LIMIT 1
         ), clock_timestamp(), $2, $3)`, [id, altitude, battery]);
      await client.query(
        `UPDATE drones SET battery_percent = (
           SELECT battery_percent FROM v_latest_telemetry WHERE drone_id = $1
         ) WHERE id = $1`, [id]);
      await client.query('COMMIT');
      return true;
    } catch (error) {
      await client.query('ROLLBACK');
      throw error;
    } finally {
      client.release();
    }
  }

  async listDrones() {
    const { rows } = await this.pool.query(
      `SELECT f.id, f.name, f.status, f.battery_percent AS battery,
         COALESCE(round(t.altitude_m), 0)::integer AS altitude
       FROM v_fleet_status f LEFT JOIN v_latest_telemetry t ON t.drone_id = f.id
       ORDER BY f.id`);
    return rows;
  }

  async findDrone(id) {
    const { rows } = await this.pool.query(
      `SELECT f.id, f.name, f.status, f.battery_percent AS battery,
         COALESCE(round(t.altitude_m), 0)::integer AS altitude
       FROM v_fleet_status f LEFT JOIN v_latest_telemetry t ON t.drone_id = f.id
       WHERE f.id = $1`,
      [id]);
    return rows[0] || null;
  }
}

module.exports = TelemetryRepository;
