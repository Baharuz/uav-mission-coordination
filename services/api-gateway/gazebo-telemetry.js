const { spawn } = require('node:child_process');
const { createInterface } = require('node:readline');
const { Pool } = require('pg');
require('dotenv').config();

const topic = process.env.GAZEBO_ODOMETRY_TOPIC || '/model/demo_uav/odometry';
const serialNumber = process.env.GAZEBO_DRONE_SERIAL || 'UAV-001';

async function main() {
  if (!process.env.DATABASE_URL) throw new Error('DATABASE_URL is required.');

  const pool = new Pool({
    connectionString: process.env.DATABASE_URL,
    connectionTimeoutMillis: 3000,
    query_timeout: 3000
  });

  try {
    const drone = await pool.query('SELECT id FROM drones WHERE serial_number = $1', [serialNumber]);
    if (!drone.rowCount) throw new Error(`Unknown drone serial number: ${serialNumber}`);

    const source = spawn('gz', ['topic', '-e', '--json-output', '-t', topic], {
      stdio: ['ignore', 'pipe', 'inherit']
    });
    const lines = createInterface({ input: source.stdout });
    const closed = new Promise(resolve => {
      source.on('error', error => {
        console.error(error.message);
        process.exitCode = 1;
      });
      source.once('close', resolve);
    });

    let stopping = false;
    let pendingWrite = Promise.resolve();
    let writing = false;
    let lastSampleAt = -Infinity;
    const stop = () => {
      stopping = true;
      lines.close();
      source.kill();
    };

    process.once('SIGINT', stop);
    process.once('SIGTERM', stop);
    console.log(`Listening to ${topic} for ${serialNumber}`);

    lines.on('line', line => {
      const now = performance.now();
      if (writing || now - lastSampleAt < 1000) return;

      let position;
      try {
        position = JSON.parse(line).pose?.position;
      } catch {
        return;
      }
      if (!position) return;
      const altitude = position.z ?? 0;
      if (!Number.isFinite(altitude) || altitude < 0 || altitude >= 999999.995) return;

      lastSampleAt = now;
      writing = true;
      pendingWrite = pool.query(
        `INSERT INTO telemetry (drone_id, altitude_m, battery_percent, recorded_at)
         SELECT id, $2, battery_percent, $3 FROM drones WHERE id = $1`,
        [drone.rows[0].id, altitude, new Date()]
      ).catch(error => {
        console.error(`Telemetry insert failed: ${error.message}`);
      }).finally(() => {
        writing = false;
      });
    });

    const exitCode = await closed;
    await pendingWrite;
    if (!stopping) throw new Error(`Gazebo topic subscriber stopped (code ${exitCode}).`);
  } finally {
    await pool.end();
  }
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
