function validId(value) {
  const id = Number(value);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

async function createMission(pool, input) {
  const name = typeof input.name === "string" ? input.name.trim() : "";
  const createdBy = validId(input.createdBy);
  if (!name || name.length > 120 || !createdBy) {
    const error = new Error("A name (1–120 characters) and valid createdBy ID are required");
    error.status = 400;
    throw error;
  }
  const user = await pool.query(
    "SELECT 1 FROM users u JOIN roles r ON r.id = u.role_id WHERE u.id = $1 AND r.name IN ('operator', 'admin')",
    [createdBy]
  );
  if (!user.rowCount) {
    const error = new Error("Creator must be an operator or admin");
    error.status = 400;
    throw error;
  }
  const result = await pool.query(
    "INSERT INTO missions (name, created_by) VALUES ($1, $2) RETURNING id, name, status, created_by, created_at",
    [name, createdBy]
  );
  return result.rows[0];
}

module.exports = { createMission, validId };
