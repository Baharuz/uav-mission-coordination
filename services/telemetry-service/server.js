const grpc = require('@grpc/grpc-js');
const protoLoader = require('@grpc/proto-loader');
const path = require('path');
const http = require('node:http');
const { Pool } = require('pg');
const TelemetryRepository = require('./repositories/telemetry-repository');

if (!process.env.DATABASE_URL) throw new Error('Telemetry Service requires DATABASE_URL');

const pool = new Pool({ connectionString: process.env.DATABASE_URL, connectionTimeoutMillis: 3000 });
pool.on('error', error => console.error('Telemetry database connection lost:', error.code));
const repository = new TelemetryRepository(pool);

const PROTO_PATH = path.join(__dirname, 'telemetry.proto');

const packageDefinition = protoLoader.loadSync(PROTO_PATH, {
  keepCase: true,
  longs: String,
  enums: String,
  defaults: true,
  oneofs: true
});

const telemetryProto =
  grpc.loadPackageDefinition(packageDefinition).telemetry;

async function getDrones(call, callback) {
  try {
    const drones = await repository.listDrones();
    callback(null, { drones });
  } catch (error) {
    console.error('Telemetry read failed:', error.code || error.name);
    callback({ code: grpc.status.UNAVAILABLE, message: 'Telemetry unavailable' });
  }
}

async function getDroneById(call, callback) {
  const id = Number(call.request?.id);
  if (!Number.isInteger(id) || id <= 0) {
    return callback({ code: grpc.status.INVALID_ARGUMENT, message: 'Valid drone ID is required' });
  }
  try {
    const drone = await repository.findDrone(id);
    if (!drone) {
      return callback({ code: grpc.status.NOT_FOUND, message: 'Drone not found' });
    }
    callback(null, drone);
  } catch (error) {
    console.error('Telemetry lookup failed:', error.code || error.name);
    callback({ code: grpc.status.UNAVAILABLE, message: 'Telemetry unavailable' });
  }
}

async function ingestTelemetry(req, res) {
  if (req.method !== 'POST' || req.url !== '/telemetry') {
    res.writeHead(404).end();
    return;
  }

  const maxBytes = 4096;
  const chunks = [];
  let bytes = 0;
  for await (const chunk of req) {
    bytes += chunk.length;
    if (bytes <= maxBytes) chunks.push(chunk);
  }
  if (bytes > maxBytes) {
    res.writeHead(413).end();
    return;
  }

  let reading;
  try {
    reading = JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    res.writeHead(400).end();
    return;
  }
  if (!reading || !Number.isSafeInteger(reading.id) || reading.id <= 0 ||
      !Number.isInteger(reading.battery) || reading.battery < 0 || reading.battery > 100 ||
      !Number.isInteger(reading.altitude) || reading.altitude < 0 || reading.altitude > 999999) {
    res.writeHead(400).end();
    return;
  }

  try {
    const recorded = await repository.record(reading);
    res.writeHead(recorded ? 204 : 404).end();
  } catch (error) {
    console.error('Telemetry write failed:', error.code || error.name);
    res.writeHead(503).end();
  }
}

const server = new grpc.Server();

server.addService(telemetryProto.TelemetryService.service, {
  GetDrones: getDrones,
  GetDroneById: getDroneById
});

server.bindAsync(
  process.env.TELEMETRY_GRPC_ADDRESS || '127.0.0.1:50051',
  grpc.ServerCredentials.createInsecure(),
  (error, port) => {
    if (error) {
      console.error(error);
      return;
    }

    console.log(`Telemetry gRPC Service running on port ${port}`);
    const ingestPort = Number(process.env.TELEMETRY_INGEST_PORT || 50052);
    http.createServer((req, res) => {
      ingestTelemetry(req, res).catch(error => {
        console.error('Telemetry request interrupted:', error.code || error.name);
        res.destroy();
      });
    }).listen(ingestPort, '127.0.0.1', () => {
      console.log(`Telemetry HTTP ingest running on port ${ingestPort}`);
    });
  }
);
