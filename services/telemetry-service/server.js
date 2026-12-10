
const grpc = require('@grpc/grpc-js');
const protoLoader = require('@grpc/proto-loader');
const path = require('path');
const http = require('node:http');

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

const drones = [
  { id: 1, name: 'UAV-01', battery: 85, status: 'active', altitude: 120 },
  { id: 2, name: 'UAV-02', battery: 62, status: 'idle', altitude: 0 },
  { id: 3, name: 'UAV-03', battery: 94, status: 'idle', altitude: 0 }
];

function getDrones(call, callback) {
  callback(null, { drones });
}

async function ingestTelemetry(req, res) {
  if (req.method !== 'POST' || req.url !== '/telemetry') {
    res.writeHead(404).end();
    return;
  }

  const maxBytes = 4096;
  const chunks = [];
  let bytes = 0;
  try {
    for await (const chunk of req) {
      bytes += chunk.length;
      if (bytes <= maxBytes) chunks.push(chunk);
    }
    if (bytes > maxBytes) {
      res.writeHead(413).end();
      return;
    }

    const reading = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if (!reading || !Number.isInteger(reading.id) ||
        !Number.isInteger(reading.battery) || reading.battery < 0 || reading.battery > 100 ||
        !Number.isInteger(reading.altitude) || reading.altitude < -2147483648 ||
        reading.altitude > 2147483647) {
      res.writeHead(400).end();
      return;
    }

    const drone = drones.find(({ id }) => id === reading.id);
    if (!drone) {
      res.writeHead(404).end();
      return;
    }
    drone.battery = reading.battery;
    drone.altitude = reading.altitude;
    res.writeHead(204).end();
  } catch {
    res.writeHead(400).end();
  }
}

const server = new grpc.Server();

server.addService(telemetryProto.TelemetryService.service, {
  GetDrones: getDrones
});

server.bindAsync(
  '127.0.0.1:50051',
  grpc.ServerCredentials.createInsecure(),
  (error, port) => {
    if (error) {
      console.error(error);
      return;
    }

    console.log(`Telemetry gRPC Service running on port ${port}`);
    const ingestPort = Number(process.env.TELEMETRY_INGEST_PORT || 50052);
    http.createServer(ingestTelemetry).listen(ingestPort, '127.0.0.1', () => {
      console.log(`Telemetry HTTP ingest running on port ${ingestPort}`);
    });
  }
);
