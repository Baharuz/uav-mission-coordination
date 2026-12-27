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

function missionWaypoints(waypoints = []) {
  if (!Array.isArray(waypoints) || waypoints.length > 25) {
    throw new MissionError(400, 'Provide at most 25 waypoints');
  }
  return waypoints.map((point, index) => {
    const sequence_no = index + 1;
    const read = (field, min, max) => {
      const value = point?.[field];
      const number = Number(value);
      if ((typeof value !== 'number' && typeof value !== 'string') ||
          String(value).trim() === '' || !Number.isFinite(number) || number < min || number > max) {
        throw new MissionError(400, `Invalid ${field} for waypoint ${sequence_no}`);
      }
      return number;
    };
    return { sequence_no, latitude: read('latitude', -90, 90),
      longitude: read('longitude', -180, 180), altitude: read('targetAltitudeM', 0, 10000) };
  });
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

module.exports = { MissionError, id, newMission, missionWaypoints, targetStatus, assertTransition, assertAssignable };
