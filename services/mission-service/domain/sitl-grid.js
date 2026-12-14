const { MissionError } = require('./mission');

const SERIALS = ['UAV-001', 'UAV-002', 'UAV-003'];
const METRES_PER_DEGREE = 111195;

function makeGrid({ rows = 3, columns = 2, cellSizeM = 6, northM = 9, eastM = 0, coordinateFrame = "GLOBAL" } = {}, fleet) {
  if (!["GLOBAL", "MISSION_NED"].includes(coordinateFrame) || !Number.isInteger(rows) || rows < 3 || rows > 12 ||
      !Number.isInteger(columns) || columns < 1 || columns > 8 ||
      !Number.isFinite(cellSizeM) || cellSizeM < 3 || cellSizeM > 15 ||
      ![northM, eastM].every(value => Number.isFinite(value) && Math.abs(value) <= 50)) {
    throw new MissionError(400, 'Invalid SITL grid size or offset');
  }
  const vehicles = SERIALS.map(serial => fleet.find(drone => drone.serial_number === serial));
  if (fleet.length !== 3 || vehicles.some(drone => !drone || !drone.connected || drone.in_air !== false)) {
    throw new MissionError(409, 'Grid requires three assigned, connected PX4 SITL vehicles on the ground');
  }
  const origin = vehicles[0];
  const local = coordinateFrame === "MISSION_NED";
  const frame = local ? origin.mission_frame_id : null;
  if (local && (!frame || vehicles.some(drone => !drone.position_valid || drone.mission_frame_id !== frame ||
      ![drone.mission_north_m, drone.mission_east_m, drone.mission_down_m].every(Number.isFinite)))) {
    throw new MissionError(409, 'Grid requires valid positions in one shared mission NED frame');
  }
  const latitude = Number(origin.latitude);
  const longitude = Number(origin.longitude);
  const metresPerLongitude = METRES_PER_DEGREE * Math.cos(latitude * Math.PI / 180);
  if (!local && (vehicles.some(drone => drone.latitude == null || drone.longitude == null) ||
      metresPerLongitude < 1000)) throw new MissionError(409, 'Unsupported SITL grid origin');

  const runs = vehicles.map((vehicle, index) => ({
    drone_id: vehicle.id, altitude_m: 8 + index * 4, mission_frame_id: frame
  }));
  const cells = [];
  const orders = [0, 0, 0];
  for (let row = 0; row < rows; row += 1) {
    const owner = Math.floor(row * runs.length / rows);
    for (let index = 0; index < columns; index += 1) {
      const column = row % 2 === 0 ? index : columns - 1 - index;
      const north = northM + (row + 0.5) * cellSizeM;
      const east = eastM + (column + 0.5 - columns / 2) * cellSizeM;
      cells.push({
        cell_row: row + 1, cell_column: column + 1, drone_id: runs[owner].drone_id,
        visit_order: ++orders[owner], north_m: north, east_m: east,
        latitude: local ? null : latitude + north / METRES_PER_DEGREE,
        longitude: local ? null : longitude + east / metresPerLongitude
      });
    }
  }
  return { runs, cells };
}

module.exports = { makeGrid };
