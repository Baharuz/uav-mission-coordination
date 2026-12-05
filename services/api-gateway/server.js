
const express = require("express");
const cors = require("cors");
const grpc = require("@grpc/grpc-js");
const protoLoader = require("@grpc/proto-loader");
const path = require("path");
const { timingSafeEqual } = require("crypto");
const { Pool } = require("pg");

require("dotenv").config();

const app = express();
const pool = new Pool({ connectionString: process.env.DATABASE_URL });

app.use(cors({ origin: process.env.FRONTEND_ORIGIN || "http://localhost:5173" }));
app.use(express.json());

const apiKeys = [
  ["viewer", process.env.VIEWER_API_KEY],
  ["operator", process.env.OPERATOR_API_KEY],
  ["admin", process.env.ADMIN_API_KEY]
].filter(([, key]) => key);

function requireRole(...allowedRoles) {
  return (req, res, next) => {
    if (apiKeys.length !== 3 || new Set(apiKeys.map(([, key]) => key)).size !== 3) {
      return res.status(503).json({ error: "API access is not configured" });
    }
    const supplied = req.get("x-api-key") || "";
    if (supplied.length > 256) return res.status(401).json({ error: "Invalid API key" });
    const suppliedBuffer = Buffer.from(supplied);
    const role = apiKeys.find(([, key]) => {
      const expected = Buffer.from(key);
      return suppliedBuffer.length === expected.length && timingSafeEqual(suppliedBuffer, expected);
    })?.[0];
    if (!role) return res.status(401).json({ error: "Invalid API key" });
    if (!allowedRoles.includes(role)) return res.status(403).json({ error: "Insufficient role" });
    req.role = role;
    next();
  };
}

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

app.get("/api/fleet", requireRole("viewer", "operator", "admin"), (req, res) => queryEndpoint(res,
  `SELECT f.*, t.latitude, t.longitude, t.altitude_m,
     CASE WHEN d.px4_connected IS NULL THEN t.recorded_at ELSE d.px4_last_seen END AS last_seen,
     d.px4_in_air AS in_air,
     CASE WHEN d.px4_connected IS NULL THEN NULL
          ELSE d.px4_connected AND COALESCE(d.px4_last_seen > now() - interval '6 seconds', false)
     END AS connected
   FROM v_fleet_status f JOIN drones d ON d.id = f.id
   LEFT JOIN v_latest_telemetry t ON t.drone_id = f.id
   ORDER BY f.id`));

app.get("/api/missions", requireRole("viewer", "operator", "admin"), (req, res) => queryEndpoint(res,
  "SELECT * FROM v_mission_summary ORDER BY created_at DESC LIMIT 100"));

app.get("/api/alerts", requireRole("viewer", "operator", "admin"), (req, res) => queryEndpoint(res,
  "SELECT * FROM v_open_alerts ORDER BY raised_at DESC LIMIT 100"));

app.get("/api/users", requireRole("admin"), (req, res) => queryEndpoint(res,
  "SELECT * FROM v_users_masked ORDER BY id"));

function validId(value) {
  const id = Number(value);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

app.post("/api/missions/:id/assign", requireRole("operator", "admin"), async (req, res) => {
  const missionId = validId(req.params.id);
  const droneId = validId(req.body.droneId);
  const operatorId = validId(req.body.operatorId);
  if (!missionId || !droneId || !operatorId) {
    return res.status(400).json({ error: "Valid IDs are required" });
  }
  try {
    await pool.query("CALL assign_drone($1, $2, $3)", [missionId, droneId, operatorId]);
    res.status(204).end();
  } catch (error) {
    console.error("Mission assignment failed:", error);
    res.status(409).json({ error: "Mission assignment failed" });
  }
});

app.post("/api/missions/:id/complete", requireRole("operator", "admin"), async (req, res) => {
  const missionId = validId(req.params.id);
  if (!missionId) return res.status(400).json({ error: "Valid mission ID is required" });
  try {
    await pool.query("CALL complete_mission($1)", [missionId]);
    res.status(204).end();
  } catch (error) {
    console.error("Mission completion failed:", error);
    res.status(409).json({ error: "Mission completion failed" });
  }
});

// Get UAV data through gRPC
app.get("/api/drones", requireRole("viewer", "operator", "admin"), (req, res) => {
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
