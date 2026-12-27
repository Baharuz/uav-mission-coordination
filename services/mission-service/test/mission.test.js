const { test } = require('node:test');
const assert = require('node:assert/strict');
const { assertAssignable, assertTransition, newMission, targetStatus } = require('../domain/mission');

test('permits only the defined lifecycle transitions', () => {
  const allowed = {
    planned: ['active', 'cancelled'],
    active: ['completed', 'cancelled'],
    completed: [],
    cancelled: []
  };
  for (const [current, targets] of Object.entries(allowed)) {
    for (const target of Object.keys(allowed)) {
      if (targets.includes(target)) {
        assert.doesNotThrow(() => assertTransition(current, target));
      } else {
        assert.throws(() => assertTransition(current, target), { status: 409 });
      }
    }
  }
  assert.throws(() => targetStatus('unknown'), { status: 400 });
});

test('accepts assignments only while planned', () => {
  assert.doesNotThrow(() => assertAssignable('planned'));
  for (const status of ['active', 'completed', 'cancelled']) {
    assert.throws(() => assertAssignable(status), { status: 409 });
  }
});

test('normalizes a new mission and rejects invalid names and creator IDs', () => {
  assert.deepEqual(newMission({ name: ' Survey ', createdBy: '2' }), { name: 'Survey', createdBy: 2 });
  for (const name of ['', ' ', 'x'.repeat(201), null]) {
    assert.throws(() => newMission({ name, createdBy: 2 }), { status: 400 });
  }
  for (const createdBy of [0, -1, true, {}, 1.5, '1e2', Number.MAX_SAFE_INTEGER + 1]) {
    assert.throws(() => newMission({ name: 'Survey', createdBy }), { status: 400 });
  }
});
