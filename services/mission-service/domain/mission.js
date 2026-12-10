class MissionError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const transitions = new Map([
  ['planned', new Set(['active', 'cancelled'])],
  ['active', new Set(['completed', 'cancelled'])],
  ['completed', new Set()],
  ['cancelled', new Set()]
]);

function id(value, field) {
  if ((typeof value !== 'number' && typeof value !== 'string') ||
      !/^[1-9][0-9]*$/.test(String(value)) || !Number.isSafeInteger(Number(value))) {
    throw new MissionError(400, `Valid ${field} is required`);
  }
  return Number(value);
}

function newMission(body) {
  const name = typeof body?.name === 'string' ? body.name.trim() : '';
  if (!name || name.length > 200) {
    throw new MissionError(400, 'Mission name must contain 1 to 200 characters');
  }
  return { name, createdBy: id(body.createdBy, 'creator ID') };
}

function targetStatus(status) {
  if (!transitions.has(status)) throw new MissionError(400, 'Invalid mission status');
  return status;
}

function assertTransition(current, target) {
  if (!transitions.get(current)?.has(target)) {
    throw new MissionError(409, `Cannot change mission status from ${current} to ${target}`);
  }
}

function assertAssignable(status) {
  if (status !== 'planned') throw new MissionError(409, 'Only planned missions accept assignments');
}

module.exports = { MissionError, id, newMission, targetStatus, assertTransition, assertAssignable };
