const express = require('express');
const { Pool } = require('pg');
const MissionRepository = require('./repositories/mission-repository');
const DashboardRepository = require('./repositories/dashboard-repository');
const MissionService = require('./mission-service');
const RunObservations = require('./repositories/run-observations');
const { MissionError, id } = require('./domain/mission');

if (!process.env.DATABASE_URL) throw new Error('Mission Service requires DATABASE_URL');

const pool = new Pool({ connectionString: process.env.DATABASE_URL, connectionTimeoutMillis: 3000 });
pool.on('error', error => console.error('Mission database connection lost:', error.code));
const missions = new MissionService(new MissionRepository(pool));
const dashboard = new DashboardRepository(pool);
const runObservations = new RunObservations(pool);
const app = express();
app.use(express.json());

app.get('/weather', async (req, res) => res.json(await missions.weatherOverview(req.query)));
app.get('/missions', async (req, res) => res.json(await missions.list()));
app.post('/missions', async (req, res) => {
  const mission = await missions.create(req.body);
  res.status(201).json(mission);
});
app.post('/missions/:id/assign', async (req, res) => {
  await missions.assign(req.params.id, req.body);
  res.sendStatus(204);
});
app.get('/missions/:id/preflight', async (req, res) => {
  res.json(await missions.preflight(req.params.id));
});

async function verifiedOverrideRole(apiKey) {
  if (!apiKey) return null;
  try {
    const gateway = process.env.API_GATEWAY_URL || 'http://127.0.0.1:3000';
    const response = await fetch(new URL('/api/session', gateway), {
      headers: { 'x-api-key': apiKey }, redirect: 'error', signal: AbortSignal.timeout(1200)
    });
    return response.ok ? (await response.json()).role : null;
  } catch {
    return null;
  }
}

app.patch('/missions/:id/status', async (req, res) => {
  const overrideWeather = req.body?.overrideWeather;
  const role = overrideWeather === true ? await verifiedOverrideRole(req.get('x-api-key')) : undefined;
  res.json(await missions.changeStatus(req.params.id, req.body?.status, { overrideWeather, role }));
});
for (const [action, status] of [['complete', 'completed'], ['cancel', 'cancelled']]) {
  app.post(`/missions/:id/${action}`, async (req, res) => {
    await missions.changeStatus(req.params.id, status);
    res.sendStatus(204);
  });
}
app.get('/missions/:id/history', async (req, res) => res.json(await missions.history(req.params.id)));
app.post('/missions/:id/sitl-grid', async (req, res) => {
  res.status(201).json(await missions.planSitl(req.params.id, req.body));
});
app.get('/missions/:id/sitl-grid', async (req, res) => res.json(await missions.sitlProgress(req.params.id)));
app.get('/missions/:id/details', async (req, res) => res.json(await missions.details(req.params.id)));
app.get('/missions/:id/observations', async (req, res) => {
  res.json(await runObservations.read(req.params.id));
});
app.post('/missions/:id/handoffs', async (req, res) => {
  res.status(201).json(await runObservations.recordHandoff(req.params.id, req.body));
});
app.get('/mission-status-history', async (req, res) => res.json(await missions.recentHistory()));
app.get('/health', async (req, res) => {
  await dashboard.checkConnection();
  res.json({ status: 'ok' });
});
app.get('/fleet/:id/telemetry', async (req, res) => {
  const requested = Number(req.query.limit ?? 50);
  const limit = Number.isInteger(requested) ? Math.min(Math.max(requested, 1), 200) : 50;
  const details = await dashboard.droneTelemetry(id(req.params.id, 'drone ID'), limit);
  if (!details) throw new MissionError(404, 'Drone not found');
  res.json(details);
});
app.get('/fleet', async (req, res) => res.json(await dashboard.fleet()));
app.get('/alerts', async (req, res) => {
  const status = ['open', 'resolved', 'all'].includes(req.query.status) ? req.query.status : 'open';
  const severity = ['info', 'warning', 'critical'].includes(req.query.severity) ? req.query.severity : null;
  res.json(await dashboard.alerts(status, severity));
});
app.post('/alerts/:id/resolve', async (req, res) => {
  const alertId = id(req.params.id, 'alert ID');
  const alert = await dashboard.resolveAlert(alertId);
  if (alert) return res.json(alert);
  if (!await dashboard.alertExists(alertId)) throw new MissionError(404, 'Alert not found');
  throw new MissionError(409, 'Alert is already resolved');
});
app.get('/operators', async (req, res) => res.json(await dashboard.operators()));
app.get('/users', async (req, res) => res.json(await dashboard.users()));

app.use((error, req, res, next) => {
  if (error instanceof MissionError || error.type === 'entity.parse.failed' || error.type === 'entity.too.large') {
    return res.status(error.status).json({
      error: error instanceof MissionError ? error.message : 'Invalid JSON request',
      ...(error.preflight && { preflight: error.preflight })
    });
  }
  console.error('Mission Service request failed:', error.code || error.name);
  res.status(503).json({ error: 'Database unavailable' });
});

const port = Number(process.env.MISSION_PORT || 3001);
app.listen(port, '127.0.0.1', () => console.log(`Mission Service listening on 127.0.0.1:${port}`));
