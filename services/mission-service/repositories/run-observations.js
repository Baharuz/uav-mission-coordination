const { MissionError, id } = require('../domain/mission');

const snapshots = `
  SELECT a.mission_id AS run_id, d.serial_number, d.id AS drone_id, t.recorded_at, t.measurement_timestamp,
    t.north_m, t.east_m, t.down_m, t.frame_id, t.mission_frame_id,
    t.mission_north_m, t.mission_east_m, t.mission_down_m,
    t.horizontal_uncertainty_m, t.uncertainty_received_at, t.uncertainty_source,
    t.battery_percent,
    ARRAY_REMOVE(ARRAY[
      CASE WHEN t.measurement_timestamp IS NULL THEN 'position_missing'
           WHEN t.position_valid IS DISTINCT FROM true THEN 'position_invalid'
           WHEN t.measurement_timestamp <= now() - interval '6 seconds' OR NOT COALESCE(d.px4_connected, false)
             THEN 'position_stale' END,
      CASE WHEN t.horizontal_uncertainty_m IS NULL THEN 'uncertainty_missing' END,
      CASE WHEN t.battery_percent IS NULL THEN 'battery_missing' END
    ], NULL) AS missing
  FROM mission_assignments a JOIN drones d ON d.id = a.drone_id
  LEFT JOIN LATERAL (
    SELECT * FROM telemetry
    WHERE mission_id = a.mission_id AND drone_id = a.drone_id AND mav_system_id IS NOT NULL
    ORDER BY recorded_at DESC, id DESC LIMIT 1
  ) t ON true
  WHERE a.mission_id = $1
  ORDER BY d.serial_number`;

function requiredText(value, field, maxLength = 500) {
  if (typeof value !== 'string' || !value.trim() || value.length > maxLength) {
    throw new MissionError(400, `Valid ${field} is required`);
  }
  return value.trim();
}

function timestamp(value, field) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}T.+(?:Z|[+-]\d{2}:\d{2})$/.test(value)
      || !Number.isFinite(Date.parse(value))) {
    throw new MissionError(400, `Valid ${field} timestamp is required`);
  }
  return new Date(value).toISOString();
}

class RunObservations {
  constructor(pool) {
    this.pool = pool;
  }

  async read(missionId) {
    const runId = id(missionId, 'run ID');
    const { rows } = await this.pool.query('SELECT id FROM missions WHERE id = $1', [runId]);
    if (!rows.length) throw new MissionError(404, 'Mission not found');
    const [observations, handoffs, records] = await Promise.all([
      this.pool.query(snapshots, [runId]),
      this.pool.query(`SELECT h.*, old.serial_number AS previous_serial, next.serial_number AS new_serial,
                       CASE WHEN h.outcome = 'failed' THEN 'failed'
                            WHEN h.approved_at IS NULL THEN 'unapproved'
                            ELSE 'approved' END AS approval_status
                       FROM mission_handoff_history h
                       JOIN drones old ON old.id = h.previous_owner
                       JOIN drones next ON next.id = h.new_owner
                       WHERE h.mission_id = $1 ORDER BY h.version DESC LIMIT 200`, [runId]),
      this.pool.query(`SELECT t.id, t.mission_id AS run_id, d.serial_number, t.drone_id,
          t.recorded_at, t.measurement_timestamp, t.north_m, t.east_m, t.down_m,
          t.frame_id, t.mission_frame_id, t.mission_north_m, t.mission_east_m, t.mission_down_m,
          t.horizontal_uncertainty_m, t.uncertainty_received_at, t.battery_percent,
          ARRAY_REMOVE(ARRAY[
            CASE WHEN t.measurement_timestamp IS NULL THEN 'position_missing'
                 WHEN t.position_valid IS DISTINCT FROM true THEN 'position_invalid' END,
            CASE WHEN t.horizontal_uncertainty_m IS NULL THEN 'uncertainty_missing' END,
            CASE WHEN t.battery_percent IS NULL THEN 'battery_missing' END
          ], NULL) AS missing
        FROM telemetry t JOIN drones d ON d.id = t.drone_id
        WHERE t.mission_id = $1 AND t.mav_system_id IS NOT NULL
        ORDER BY t.recorded_at DESC, t.id DESC LIMIT 100`, [runId])
    ]);
    return { run_id: String(runId), observations: observations.rows, records: records.rows, handoffs: handoffs.rows };
  }

  async recordHandoff(missionId, body) {
    const runId = id(missionId, 'run ID');
    const version = id(body?.version, 'version');
    const previous = id(body?.previousOwner, 'previous owner');
    const next = id(body?.newOwner, 'new owner');
    const { outcome } = body;
    if (previous === next || version > 2147483647 || !['accepted', 'failed'].includes(outcome)) {
      throw new MissionError(400, 'Invalid handoff owners, version or outcome');
    }
    const method = requiredText(body.method, 'method', 100);
    const reason = requiredText(body.decisionReason, 'decision reason');
    const acceptedAt = outcome === 'accepted' ? timestamp(body.acceptedAt, 'acceptance') : null;
    const lease = body.leaseExpiresAt == null ? null : timestamp(body.leaseExpiresAt, 'lease expiry');
    const approvedAt = body.approvedAt == null ? null : timestamp(body.approvedAt, 'approval');
    const error = outcome === 'failed' ? requiredText(body.errorReason, 'failure reason') : null;
    if (acceptedAt && (!lease || lease <= acceptedAt)) {
      throw new MissionError(400, 'Lease must expire after acceptance');
    }

    if (approvedAt && (!acceptedAt || approvedAt < acceptedAt || approvedAt >= lease)) {
      throw new MissionError(400, 'Approval requires acceptance and an unexpired lease');
    }

    const { rows } = await this.pool.query(`
      WITH observations AS (${snapshots})
      INSERT INTO mission_handoff_history
        (mission_id, version, previous_owner, new_owner, outcome, accepted_at,
         lease_expires_at, error_reason, method, decision_reason, approved_at, observations)
      SELECT $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11,
        (SELECT jsonb_agg(to_jsonb(observations) ORDER BY serial_number) FROM observations)
      WHERE EXISTS (SELECT 1 FROM observations WHERE drone_id = $3)
        AND EXISTS (SELECT 1 FROM observations WHERE drone_id = $4)
      ON CONFLICT (mission_id, version) DO NOTHING
      RETURNING *, CASE WHEN outcome = 'failed' THEN 'failed'
                        WHEN approved_at IS NULL THEN 'unapproved'
                        ELSE 'approved' END AS approval_status`,
      [runId, version, previous, next, outcome, acceptedAt, lease, error, method, reason, approvedAt]);
    if (!rows.length) throw new MissionError(409, 'Owners must belong to the run and version must be unused');
    return rows[0];
  }
}

module.exports = RunObservations;
