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
      'SELECT * FROM v_mission_summary ORDER BY created_at DESC, id DESC LIMIT 100');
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
