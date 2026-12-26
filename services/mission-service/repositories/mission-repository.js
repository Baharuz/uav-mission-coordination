class MissionRepository {
  constructor(db) {
    this.db = db;
  }

  async transaction(operation) {
    const client = await this.db.connect();
    try {
      await client.query('BEGIN');
      const result = await operation(new MissionRepository(client));
      await client.query('COMMIT');
      return result;
    } catch (error) {
      await client.query('ROLLBACK');
      throw error;
    } finally {
      client.release();
    }
  }

  async create({ name, createdBy }) {
    const { rows } = await this.db.query(
      'INSERT INTO missions(name, created_by) VALUES ($1, $2) RETURNING *',
      [name, createdBy]);
    return rows[0];
  }

  async list() {
    const { rows } = await this.db.query(
      `SELECT s.*, m.created_by, u.display_name AS created_by_name
       FROM v_mission_summary s JOIN missions m ON m.id = s.id JOIN users u ON u.id = m.created_by
       ORDER BY s.created_at DESC, s.id DESC LIMIT 100`);
    return rows;
  }

  async insertWaypoints(id, waypoints) {
    if (!waypoints.length) return;
    await this.db.query(
      `INSERT INTO waypoints (mission_id, sequence_no, latitude, longitude, target_altitude_m)
       SELECT $1, w.sequence_no, w.latitude, w.longitude, w.altitude
       FROM jsonb_to_recordset($2::jsonb) AS
         w(sequence_no integer, latitude numeric, longitude numeric, altitude numeric)`,
      [id, JSON.stringify(waypoints)]);
  }

  async summary(id) {
    const { rows } = await this.db.query(
      `SELECT s.*, m.created_by, u.display_name AS created_by_name
       FROM v_mission_summary s JOIN missions m ON m.id = s.id JOIN users u ON u.id = m.created_by
       WHERE s.id = $1`, [id]);
    return rows[0];
  }

  async assignments(id) {
    const { rows } = await this.db.query(
      `SELECT a.mission_id, a.drone_id, d.name AS drone_name, d.serial_number, d.model, d.status AS drone_status,
         d.battery_percent, a.operator_id, u.display_name AS operator_name, a.assigned_at
       FROM mission_assignments a JOIN drones d ON d.id = a.drone_id JOIN users u ON u.id = a.operator_id
       WHERE a.mission_id = $1 ORDER BY a.assigned_at DESC`, [id]);
    return rows;
  }

  async firstWaypoint(id) {
    const { rows } = await this.db.query(
      `SELECT latitude::float8 AS latitude, longitude::float8 AS longitude,
              target_altitude_m::float8 AS "targetAltitudeM"
       FROM waypoints WHERE mission_id = $1 ORDER BY sequence_no LIMIT 1`, [id]);
    return rows[0];
  }

  async weatherAlert(missionId, droneId, severity, message) {
    await this.db.query(
      'INSERT INTO alerts(mission_id, drone_id, severity, message) VALUES ($1, $2, $3, $4)',
      [missionId, droneId, severity, message]);
  }

  async waypoints(id) {
    const { rows } = await this.db.query(
      'SELECT * FROM waypoints WHERE mission_id = $1 ORDER BY sequence_no', [id]);
    return rows;
  }

  async sitlFleet(id) {
    const { rows } = await this.db.query(
      `SELECT d.id, d.serial_number, d.px4_in_air AS in_air,
         f.position_valid, f.mission_frame_id, f.mission_north_m, f.mission_east_m, f.mission_down_m,
         d.px4_connected AND d.px4_last_seen > now() - interval '6 seconds' AS connected,
         t.latitude, t.longitude
       FROM mission_assignments a JOIN drones d ON d.id = a.drone_id
       JOIN v_fleet_status f ON f.id = d.id
       LEFT JOIN v_latest_telemetry t ON t.drone_id = d.id WHERE a.mission_id = $1`, [id]);
    return rows;
  }

  async saveSitlGrid(id, { runs, cells }) {
    await this.db.query(
      `INSERT INTO sitl_mission_runs (mission_id, drone_id, altitude_m, mission_frame_id)
       SELECT $1, drone_id, altitude_m, mission_frame_id FROM jsonb_to_recordset($2::jsonb)
         AS r(drone_id bigint, altitude_m integer, mission_frame_id text)`, [id, JSON.stringify(runs)]);
    await this.db.query(
      `INSERT INTO sitl_mission_cells
         (mission_id, cell_row, cell_column, drone_id, visit_order, north_m, east_m, latitude, longitude)
       SELECT $1, cell_row, cell_column, drone_id, visit_order, north_m, east_m, latitude, longitude
       FROM jsonb_to_recordset($2::jsonb) AS c(cell_row integer, cell_column integer,
         drone_id bigint, visit_order integer, north_m numeric, east_m numeric, latitude numeric, longitude numeric)`,
      [id, JSON.stringify(cells)]);
  }

  async sitlGrid(id) {
    const [runs, cells] = await Promise.all([
      this.db.query(
        `SELECT r.*, d.serial_number FROM sitl_mission_runs r JOIN drones d ON d.id = r.drone_id
         WHERE r.mission_id = $1 ORDER BY d.serial_number`, [id]),
      this.db.query(
        `SELECT c.*, d.serial_number FROM sitl_mission_cells c JOIN drones d ON d.id = c.drone_id
         WHERE c.mission_id = $1 ORDER BY c.cell_row, c.cell_column`, [id])
    ]);
    return { runs: runs.rows, cells: cells.rows };
  }

  async recentHistory(id = null) {
    const { rows } = await this.db.query(
      `SELECT h.id, h.mission_id, m.name AS mission_name, h.previous_status AS old_status,
         h.new_status, h.changed_at FROM mission_status_history h JOIN missions m ON m.id = h.mission_id
       WHERE ($1::bigint IS NULL OR h.mission_id = $1)
       ORDER BY h.changed_at DESC, h.id DESC LIMIT 100`, [id]);
    return rows;
  }

  async find(id) {
    const { rows } = await this.db.query('SELECT * FROM missions WHERE id = $1', [id]);
    return rows[0];
  }

  async lock(id) {
    const { rows } = await this.db.query('SELECT * FROM missions WHERE id = $1 FOR NO KEY UPDATE', [id]);
    return rows[0];
  }

  async assign(id, droneId, operatorId) {
    await this.db.query('CALL assign_drone($1, $2, $3)', [id, droneId, operatorId]);
  }

  async lockAssignedDrones(id) {
    const { rows } = await this.db.query(
      `SELECT d.id FROM mission_assignments a JOIN drones d ON d.id = a.drone_id
       WHERE a.mission_id = $1 ORDER BY d.id FOR UPDATE OF d`, [id]);
    return rows.map(row => row.id);
  }

  async allDronesAvailable(ids) {
    const { rows } = await this.db.query(
      'SELECT bool_and(drone_is_available(id)) AS available FROM drones WHERE id = ANY($1::bigint[])',
      [ids]);
    return rows[0].available === true;
  }

  async setDroneStatus(ids, status) {
    await this.db.query('UPDATE drones SET status = $2 WHERE id = ANY($1::bigint[])', [ids, status]);
  }

  async start(id) {
    await this.db.query("UPDATE missions SET status = 'active', started_at = clock_timestamp() WHERE id = $1", [id]);
  }

  async complete(id) {
    await this.db.query('CALL complete_mission($1)', [id]);
  }

  async cancel(id) {
    await this.db.query(
      `UPDATE missions SET status = 'cancelled',
       completed_at = CASE WHEN started_at IS NULL THEN NULL ELSE clock_timestamp() END WHERE id = $1`, [id]);
  }

  async history(id) {
    const { rows } = await this.db.query(
      `SELECT id, mission_id, previous_status, new_status, changed_at
       FROM mission_status_history WHERE mission_id = $1 ORDER BY id`, [id]);
    return rows;
  }
}

module.exports = MissionRepository;
