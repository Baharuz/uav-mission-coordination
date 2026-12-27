const { test } = require('node:test');
const assert = require('node:assert/strict');
const net = require('node:net');
const { EventEmitter } = require('node:events');
const { createSystemStatusChecker } = require('../system-status');

test('SOA panel checks Open-Meteo independently and degrades only the preflight flow', async t => {
  t.mock.method(net, 'createConnection', () => {
    const socket = new EventEmitter();
    socket.destroy = () => {};
    queueMicrotask(() => socket.emit('connect'));
    return socket;
  });
  const current = {
    time: 1798186500, temperature_2m: 16, relative_humidity_2m: 82,
    wind_direction_10m: 0, wind_speed_10m: 3, wind_speed_80m: 15, wind_speed_120m: 27,
    weather_code: 85, precipitation: 0
  };
  let mode = 'valid';
  const calls = [];
  t.mock.method(globalThis, 'fetch', async (input, options) => {
    const url = new URL(input);
    if (url.hostname === 'api.open-meteo.com') {
      calls.push(url.pathname);
      assert.ok(options.signal instanceof AbortSignal);
      assert.match(url.searchParams.get('current'), /wind_speed_120m/);
      if (mode === 'timeout') throw new DOMException('Private upstream details', 'TimeoutError');
      if (mode === 'partial') return Response.json({ current: { ...current, wind_speed_80m: null } });
      if (mode === 'http-error') return new Response('rate limited', { status: 429 });
      return Response.json({ current });
    }
    if (url.pathname === '/health') return Response.json({ status: 'ok' });
    if (url.pathname.endsWith('fleet.wsdl')) return new Response('FleetSoapBinding');
    return new Response('serviceDetail fleet.wsdl');
  });
  const check = createSystemStatusChecker({
    missionService: 'http://127.0.0.1:3001',
    telemetryClient: { GetDrones: (_, __, done) => done(null, { drones: [] }) },
    env: {}
  });
  for (mode of ['valid', 'timeout', 'partial', 'http-error', 'valid']) {
    const report = await check('viewer');
    const online = mode === 'valid';
    assert.equal(report.components.length, 7);
    assert.equal(report.flows.length, 4);
    assert.equal(report.summary.online, online ? 7 : 6);
    const provider = report.components.find(c => c.id === 'open-meteo');
    assert.equal(provider.category, 'Harici API');
    assert.equal(provider.status, online ? 'online' : 'offline');
    const flow = report.flows.find(f => f.id === 'mission-preflight');
    assert.deepEqual(flow.steps.map(s => s.label), ['Görev', 'Open-Meteo', 'Pre-Flight']);
    assert.equal(flow.status, online ? 'online' : 'degraded');
    assert.ok(report.flows.filter(f => f !== flow).every(f => f.status === 'online'));
    assert.doesNotMatch(JSON.stringify(report), /Private upstream details/);
  }
  assert.deepEqual(calls, Array(5).fill('/v1/forecast'));
});
