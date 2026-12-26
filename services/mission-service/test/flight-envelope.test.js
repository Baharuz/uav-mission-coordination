const { test } = require('node:test');
const assert = require('node:assert/strict');
const { evaluateDrone, evaluateFleet, windLevel } = require('../domain/flight-envelope');
const { createWeatherService, MANISA } = require('../../weather-service/current-weather');
const MissionService = require('../mission-service');

const quad = { drone_id: '2', serial_number: 'UAV-002', model: 'Quadcopter', battery_percent: 62 };
const wing = { drone_id: '3', serial_number: 'UAV-003', model: 'Fixed Wing', battery_percent: 94 };
const calm = { windSpeedKmh: 10, windHeightM: 120, precipitationMm: 0, weatherCode: 0 };
const point = { latitude: 0, longitude: 0, targetAltitudeM: 120 };
const forecast = { windSpeedsKmh: { 10: 12, 80: 30, 120: 42 }, precipitationMm: 0, weatherCode: 1 };

test('nearest wind level, including equidistant levels', () => {
  assert.deepEqual([0, 10, 44, 45, 80, 99, 100, 120, 1000].map(windLevel),
    [10, 10, 10, 80, 80, 80, 120, 120, 120]);
});

for (const [drone, wind, rain] of [[quad, [25, 35], [0.5, 2]], [wing, [35, 50], [1, 4]]]) {
  test(drone.model + ': strict wind and precipitation thresholds', () => {
    for (const [key, [warning, limit]] of [['windSpeedKmh', wind], ['precipitationMm', rain]]) {
      for (const [value, expected] of [[warning, 'go'], [warning + .01, 'caution'],
        [limit, 'caution'], [limit + .01, 'no_go']]) {
        assert.equal(evaluateDrone(drone, { ...calm, [key]: value }).decision, expected);
      }
    }
    for (const [battery_percent, expected] of [[39, 'no_go'], [40, 'caution']]) {
      assert.equal(evaluateDrone({ ...drone, battery_percent }, { ...calm, windSpeedKmh: wind[1] }).decision, expected);
    }
    assert.equal(evaluateDrone({ ...drone, battery_percent: 30 }, { ...calm, precipitationMm: rain[1] }).decision, 'caution');
    for (const [start, end, level] of [[45, 48, 'caution'], [71, 77, 'no_go'], [95, 99, 'no_go']]) {
      for (let code = start; code <= end; code++) {
        assert.equal(evaluateDrone(drone, { ...calm, weatherCode: code }).decision, level);
      }
    }
  });
}

test('same 120 m wind, different decisions; highest severity wins', () => {
  const check = evaluateFleet(1, point, [quad, wing], { ...calm, windSpeedKmh: 42, weatherCode: 45 });
  assert.deepEqual(check.vehicles.map(d => d.decision), ['no_go', 'caution']);
  assert.equal(check.decision, 'no_go');
  assert.match(check.vehicles[0].reasons.join(' '), /120 m.*42.*35.*Sis/);
  assert.equal(evaluateDrone({ ...wing, model: 'Fixed-Wing' }, { ...calm, windSpeedKmh: 31 }).decision, 'go');
});

test('coordinate cache coalesces concurrent calls, separates points and expires after five minutes', async t => {
  const seen = [];
  let now = 1000;
  t.mock.method(Date, 'now', () => now);
  const weather = createWeatherService(async url => {
    seen.push(url.searchParams);
    return { ok: true, json: async () => ({ current: {
      time: 1798186500, temperature_2m: 18, precipitation: 0, relative_humidity_2m: 67,
      weather_code: 2, wind_speed_10m: 12, wind_direction_10m: 315, wind_speed_80m: 30, wind_speed_120m: 42
    } }) };
  });
  const [a, b] = await Promise.all([weather(point), weather({ ...point, targetAltitudeM: 80 })]);
  assert.deepEqual(a.windSpeedsKmh, { 10: 12, 80: 30, 120: 42 });
  assert.equal(a, b);
  assert.equal(seen[0].get('latitude'), '0');
  assert.match(seen[0].get('current'), /wind_speed_80m,wind_speed_120m/);
  assert.equal((await weather()).location, 'Manisa');
  assert.equal(seen.length, 2);
  now += 299999;
  await weather(point);
  assert.equal(seen.length, 2);
  now += 1;
  await weather(point);
  assert.equal(seen.length, 3);
});

function setup(provider = async () => forecast) {
  const state = { status: 'planned', waypoint: point, drones: [quad, wing], alerts: [], changes: [] };
  const repo = {
    find: async () => ({ id: 1, status: state.status }),
    firstWaypoint: async () => state.waypoint,
    assignments: async () => state.drones,
    lock: async () => ({ id: 1, status: state.status }),
    lockAssignedDrones: async () => state.drones.map(d => d.drone_id),
    allDronesAvailable: async () => true,
    transaction: async fn => {
      const response = await fn(repo);
      state.changes.push('commit');
      return response;
    },
    start: async () => { state.status = 'active'; },
    setDroneStatus: async () => state.changes.push('drones'),
    weatherAlert: async (...args) => state.alerts.push(args)
  };
  return { state, repo, service: new MissionService(repo, provider) };
}

test('GET has no writes, blocked activation commits only critical alerts', async () => {
  const { state, service } = setup();
  assert.equal((await service.preflight(1)).weather.windSpeedKmh, 42);
  assert.deepEqual([state.changes, state.alerts], [[], []]);
  await assert.rejects(service.changeStatus(1, 'active'), err => err.status === 409 && err.preflight.decision === 'no_go');
  assert.deepEqual(state.changes, ['commit']);
  assert.equal(state.status, 'planned');
  assert.equal(state.alerts.length, 1);
  assert.deepEqual(state.alerts[0].slice(0, 3), [1, 2, 'critical']);
  assert.match(state.alerts[0][3], /120 m.*42 km\/sa/);
});

test('explicit override is restricted to operator and admin; each affected vehicle gets a warning', async () => {
  for (const role of ['viewer', undefined]) {
    await assert.rejects(setup().service.changeStatus(1, 'active', { overrideWeather: true, role }), { status: 403 });
  }
  for (const role of ['operator', 'admin']) {
    const { service, state } = setup(async () => ({ ...forecast, weatherCode: 95 }));
    const result = await service.changeStatus(1, 'active', { overrideWeather: true, role });
    assert.equal(result.weatherOverridden, true);
    assert.equal(state.status, 'active');
    assert.deepEqual(state.alerts.map(a => a.slice(0, 3)), [[1, 2, 'warning'], [1, 3, 'warning']]);
  }
  await assert.rejects(setup().service.changeStatus(1, 'active', { overrideWeather: 'true' }), { status: 400 });
});

test('no waypoint uses Manisa, unavailable weather allows activation, assignment rules still apply', async () => {
  const { state, service } = setup(async p => {
    assert.equal(p.latitude, MANISA.latitude);
    assert.equal(p.longitude, MANISA.longitude);
    throw new Error('Timeout');
  });
  state.waypoint = null;
  const check = await service.preflight(1);
  assert.equal(check.point.source, 'manisa');
  assert.equal(check.weatherStatus, 'weather_unavailable');
  assert.equal(check.decision, 'caution');
  assert.equal((await service.changeStatus(1, 'active')).status, 'active');
  const empty = setup(async () => { throw new Error('offline'); });
  empty.state.drones = [];
  await assert.rejects(empty.service.changeStatus(1,'active'), { status: 409 });
});

test('activation checks current battery and rejects changed waypoints or unavailable aircraft', async () => {
  const { state, service } = setup();
  state.waypoint = { ...point, targetAltitudeM: 80 };
  assert.equal((await service.preflight(1)).decision, 'caution');
  state.drones = [{ ...quad, battery_percent: 39 }];
  await assert.rejects(service.changeStatus(1, 'active'), { status: 409 });
  const changed = setup(async () => { changed.state.waypoint = null; return forecast; });
  await assert.rejects(changed.service.changeStatus(1, 'active'), { status: 409 });
  const busy = setup();
  busy.repo.allDronesAvailable = async () => false;
  await assert.rejects(busy.service.changeStatus(1, 'active', { overrideWeather: true, role: 'admin' }), { status: 409 });
});

test('HTTP errors, invalid readings and timeouts clear the pending request for the next preview', async () => {
  const providers = [
    async () => ({ ok: false }),
    async () => ({ ok: true, json: async () => ({ current: { time: 999, wind_speed_10m: 5 } }) }),
    async () => { throw new DOMException('timeout', 'TimeoutError'); }
  ];
  let calls = 0;
  const weather = createWeatherService(async (...args) => providers[calls++](...args));
  for (let i = 0; i < providers.length; i++) {
    const { service } = setup(weather);
    const check = await service.preflight(1);
    assert.equal(check.weatherStatus, 'weather_unavailable');
    assert.equal(check.weather, null);
    assert.ok(check.vehicles.every(d => d.decision === 'caution'));
  }
  assert.equal(calls, 3);
});

test('snow showers and freezing precipitation block both profiles at every level even at zero mm', async () => {
  for (const weatherCode of [56, 57, 66, 67, 85, 86]) {
    const { service } = setup(async () => ({ ...forecast, weatherCode, precipitationMm: 0,
      windSpeedsKmh: { 10: 1, 80: 1, 120: 1 } }));
    const overview = await service.weatherOverview();
    assert.equal(overview.flightOutlook.length, 3);
    for (const level of overview.flightOutlook) {
      for (const decision of [level.quadcopter, level.fixedWing]) {
        assert.equal(decision.decision, 'no_go');
        assert.match(decision.reasons.join(' '), weatherCode >= 85 ? /Kar sağanağı/ : /buzlanma/);
      }
    }
    assert.equal((await service.preflight(1)).decision, 'no_go');
    await assert.rejects(service.changeStatus(1, 'active'), { status: 409 });
  }
});

test('overview ignores vehicle battery while preflight uses live battery, adjacent rain codes retain their rules', async () => {
  for (const weatherCode of [55, 61, 65, 80, 81, 82]) {
    assert.equal(evaluateDrone(quad, { ...calm, weatherCode }).decision, 'go');
  }
  const { service, state } = setup();
  state.waypoint = { ...point, targetAltitudeM: 80 };
  state.drones = [{ ...quad, battery_percent: 39 }];
  const level = (await service.weatherOverview()).flightOutlook.find(level => level.windHeightM === 80);
  assert.equal(level.quadcopter.decision, 'caution');
  assert.equal(level.fixedWing.decision, 'go');
  assert.equal((await service.preflight(1)).decision, 'no_go');
});

test('offline generic weather card returns 503, preflight stays accessible with caution', async () => {
  const { service } = setup(async () => { throw new Error('Offline'); });
  await assert.rejects(service.weatherOverview(), { status: 503 });
  assert.equal((await service.preflight(1)).weatherStatus, 'weather_unavailable');
});

test('weatherOverview accepts optional coordinates and rejects partial or out-of-range queries', async () => {
  const requested = [];
  const { service } = setup(async point => {
    requested.push(point);
    return { ...calm, windSpeedsKmh: { 10: 15, 80: 28, 120: 40 } };
  });
  const custom = await service.weatherOverview({ lat: '40.15532', lon: '26.41416' });
  assert.deepEqual(requested[0], { latitude: 40.1553, longitude: 26.4142 });
  assert.deepEqual(custom.coordinates, { latitude: 40.1553, longitude: 26.4142 });
  assert.equal(custom.flightOutlook.length, 3);
  await assert.rejects(service.weatherOverview({ lat: '40.15' }), { status: 400 });
  await assert.rejects(service.weatherOverview({ lat: '95', lon: '27' }), { status: 400 });
  await assert.rejects(service.weatherOverview({ lat: 'abc', lon: '27' }), { status: 400 });
});
