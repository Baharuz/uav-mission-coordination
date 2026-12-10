const express = require('express');
const { Pool } = require('pg');
const MissionRepository = require('./repositories/mission-repository');
const DashboardRepository = require('./repositories/dashboard-repository');
const MissionService = require('./mission-service');
const { MissionError } = require('./domain/mission');

if (!process.env.DATABASE_URL) throw new Error('Mission Service requires DATABASE_URL');

const pool = new Pool({ connectionString: process.env.DATABASE_URL, connectionTimeoutMillis: 3000 });
pool.on('error', error => console.error('Mission database connection lost:', error.code));
const missions = new MissionService(new MissionRepository(pool));
const dashboard = new DashboardRepository(pool);
const app = express();
app.use(express.json());

app.get('/missions', async (req, res) => res.json(await missions.list()));
app.post('/missions', async (req, res) => {
  const mission = await missions.create(req.body);
  res.status(201).json(mission);
});
app.post('/missions/:id/assign', async (req, res) => {
  await missions.assign(req.params.id, req.body);
  res.sendStatus(204);
});
app.patch('/missions/:id/status', async (req, res) => {
  res.json(await missions.changeStatus(req.params.id, req.body?.status));
});
for (const [action, status] of [['complete', 'completed'], ['cancel', 'cancelled']]) {
  app.post(`/missions/:id/${action}`, async (req, res) => {
    await missions.changeStatus(req.params.id, status);
    res.sendStatus(204);
  });
}
app.get('/missions/:id/history', async (req, res) => res.json(await missions.history(req.params.id)));
app.get('/fleet', async (req, res) => res.json(await dashboard.fleet()));
app.get('/alerts', async (req, res) => res.json(await dashboard.alerts()));
app.get('/users', async (req, res) => res.json(await dashboard.users()));

app.use((error, req, res, next) => {
  if (error instanceof MissionError || error.type === 'entity.parse.failed' || error.type === 'entity.too.large') {
    return res.status(error.status).json({ error: error instanceof MissionError ? error.message : 'Invalid JSON request' });
  }
  console.error('Mission Service request failed:', error.code || error.name);
  res.status(503).json({ error: 'Database unavailable' });
});

const port = Number(process.env.MISSION_PORT || 3001);
app.listen(port, '127.0.0.1', () => console.log(`Mission Service listening on 127.0.0.1:${port}`));
