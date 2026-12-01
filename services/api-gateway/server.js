
const express = require("express");
const cors = require("cors");
const grpc = require("@grpc/grpc-js");
const protoLoader = require("@grpc/proto-loader");
const path = require("path");
const { Pool } = require("pg");

require("dotenv").config();

const app = express();
const pool = new Pool({ connectionString: process.env.DATABASE_URL });

app.use(cors());
app.use(express.json());

// Telemetry Service gRPC contract
const PROTO_PATH = path.join(
  __dirname,
  "../telemetry-service/telemetry.proto"
);

const packageDefinition = protoLoader.loadSync(PROTO_PATH, {
  keepCase: true,
  longs: String,
  enums: String,
  defaults: true,
  oneofs: true
});

const telemetryProto =
  grpc.loadPackageDefinition(packageDefinition).telemetry;

// gRPC client
const telemetryClient = new telemetryProto.TelemetryService(
  "127.0.0.1:50051",
  grpc.credentials.createInsecure()
);

// Health endpoint
app.get("/api/health", (req, res) => {
  res.json({
    status: "ok",
    service: "UAV API Gateway"
  });
});

async function queryEndpoint(res, sql, params = []) {
  try {
    const result = await pool.query(sql, params);
    res.json(result.rows);
  } catch (error) {
    console.error("Database query error:", error);
    res.status(503).json({ error: "Database unavailable" });
  }
}

app.get("/api/fleet", (req, res) => queryEndpoint(res,
  `SELECT f.*, t.altitude_m, t.recorded_at AS last_seen
   FROM v_fleet_status f LEFT JOIN v_latest_telemetry t ON t.drone_id = f.id
   ORDER BY f.id`));

app.get("/api/missions", (req, res) => queryEndpoint(res,
  "SELECT * FROM v_mission_summary ORDER BY created_at DESC LIMIT 100"));

app.get("/api/alerts", (req, res) => queryEndpoint(res,
  "SELECT * FROM v_open_alerts ORDER BY raised_at DESC LIMIT 100"));

// Get UAV data through gRPC
app.get("/api/drones", (req, res) => {
  const deadline = new Date(Date.now() + 3000);

  telemetryClient.GetDrones({}, { deadline }, (error, response) => {
    if (error) {
      console.error("Telemetry gRPC error:", error.message);

      return res.status(503).json({
        error: "Telemetry service unavailable"
      });
    }

    res.json(response.drones);
  });
});

const PORT = process.env.PORT || 3000;

app.listen(PORT, () => {
  console.log(`API Gateway running on http://localhost:${PORT}`);
});
