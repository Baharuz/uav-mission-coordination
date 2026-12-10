const { test } = require('node:test');
const assert = require('node:assert/strict');
const { makeGrid } = require('../domain/sitl-grid');

const fleet = ['UAV-001', 'UAV-002', 'UAV-003'].map((serial, index) => ({
  id: String(index + 1), serial_number: serial, latitude: 47.397971, longitude: 8.546164,
  connected: true, in_air: false
}));

test('assigns each grid cell exactly once and orders visits per aircraft', () => {
  const { runs, cells } = makeGrid({ rows: 5, columns: 3 }, [...fleet].reverse());
  assert.deepEqual(runs.map(run => run.drone_id), ['1', '2', '3']);
  assert.equal(cells.length, 15);
  assert.equal(new Set(cells.map(cell => `${cell.cell_row},${cell.cell_column}`)).size, 15);
  for (const run of runs) {
    const owned = cells.filter(cell => cell.drone_id === run.drone_id);
    assert(owned.length > 0);
    assert.deepEqual(owned.map(cell => cell.visit_order), owned.map((_, index) => index + 1));
  }
  assert.deepEqual(cells.slice(3, 6).map(cell => cell.cell_column), [3, 2, 1]);
});

test('requires a bounded grid and three connected grounded SITL vehicles', () => {
  assert.throws(() => makeGrid({ rows: 2 }, fleet), { status: 400 });
  assert.throws(() => makeGrid({}, fleet.slice(0, 2)), { status: 409 });
  assert.throws(() => makeGrid({}, [{ ...fleet[0], in_air: true }, ...fleet.slice(1)]), { status: 409 });
});
