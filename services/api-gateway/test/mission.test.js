const test = require("node:test");
const assert = require("node:assert/strict");
const { createMission, validId } = require("../mission-service");

test("validId accepts only positive safe integers", () => {
  assert.equal(validId("2"), 2);
  for (const value of [0, -1, "abc", 1.5, Number.MAX_SAFE_INTEGER + 1]) assert.equal(validId(value), null);
});

test("creates planned mission for an operator with parameterized SQL", async () => {
  const calls = [];
  const pool = { async query(sql, params) {
    calls.push({ sql, params });
    return calls.length === 1 ? { rowCount: 1 } : { rows: [{ id: 8, name: "Survey", status: "planned" }] };
  }};
  const mission = await createMission(pool, { name: "  Survey  ", createdBy: 2 });
  assert.equal(mission.id, 8);
  assert.deepEqual(calls[0].params, [2]);
  assert.deepEqual(calls[1].params, ["Survey", 2]);
  assert.match(calls[1].sql, /INSERT INTO missions/);
});

test("rejects invalid input before database access", async () => {
  const pool = { query() { throw new Error("Database should not be called"); } };
  for (const input of [{ name: "", createdBy: 2 }, { name: "A", createdBy: 0 }, { name: "A".repeat(121), createdBy: 2 }]) {
    await assert.rejects(createMission(pool, input), { status: 400 });
  }
});

test("rejects creator without operator or admin role", async () => {
  const pool = { query: async () => ({ rowCount: 0 }) };
  await assert.rejects(createMission(pool, { name: "Survey", createdBy: 2 }), { status: 400 });
});

test("propagates database failure", async () => {
  const pool = { query: async () => { throw new Error("database offline"); } };
  await assert.rejects(createMission(pool, { name: "Survey", createdBy: 2 }), /database offline/);
});
