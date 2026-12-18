
const express = require("express");
const cors = require("cors");
const grpc = require("@grpc/grpc-js");
const protoLoader = require("@grpc/proto-loader");
const path = require("path");
const { timingSafeEqual } = require("crypto");
const { Pool } = require("pg");
const fs = require("fs");
const { createMission, validId } = require("./mission-service");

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
  `SELECT f.*, t.altitude_m, t.recorded_at AS last_seen
   FROM v_fleet_status f LEFT JOIN v_latest_telemetry t ON t.drone_id = f.id
   ORDER BY f.id`));

app.get("/api/missions", requireRole("viewer", "operator", "admin"), (req, res) => queryEndpoint(res,
  "SELECT * FROM v_mission_summary ORDER BY created_at DESC LIMIT 100"));

app.get("/api/alerts", requireRole("viewer", "operator", "admin"), (req, res) => queryEndpoint(res,
  "SELECT * FROM v_open_alerts ORDER BY raised_at DESC LIMIT 100"));

app.get("/api/users", requireRole("admin"), (req, res) => queryEndpoint(res,
  "SELECT * FROM v_users_masked ORDER BY id"));


app.post("/api/missions", requireRole("operator", "admin"), async (req, res) => {
  try {
    const mission = await createMission(pool, req.body || {});
    res.status(201).json(mission);
  } catch (error) {
    if (error.status) return res.status(error.status).json({ error: error.message });
    console.error("Mission creation failed:", error);
    res.status(503).json({ error: "Database unavailable" });
  }
});

const xmlEscape = value => String(value).replace(/[<>&"']/g, character =>
  ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&apos;" })[character]);

app.get("/soap/mission", (req, res) => {
  if (!Object.prototype.hasOwnProperty.call(req.query, "wsdl")) return res.status(404).end();
  const endpoint = process.env.SOAP_PUBLIC_URL || `http://localhost:${process.env.PORT || 3000}/soap/mission`;
  const wsdl = fs.readFileSync(path.join(__dirname, "mission.wsdl"), "utf8")
    .replace("http://localhost:3000/soap/mission", xmlEscape(endpoint));
  res.type("application/xml").send(wsdl);
});

app.post("/soap/mission", express.text({ type: ["text/xml", "application/soap+xml"], limit: "32kb" }), requireRole("operator", "admin"), async (req, res) => {
  const xml = req.body;
  const body = typeof xml === "string" && !/<!DOCTYPE|<!ENTITY/i.test(xml)
    ? xml.match(/<(?:[\\w.-]+:)?Body\\b[^>]*>([\\s\\S]*?)<\\/(?:[\\w.-]+:)?Body>/i)?.[1]
    : null;
  const request = body?.match(/<(?:[\\w.-]+:)?CreateMissionRequest\\b[^>]*>([\\s\\S]*?)<\\/(?:[\\w.-]+:)?CreateMissionRequest>/i)?.[1];
  const name = request?.match(/<(?:[\\w.-]+:)?name>([^<]*)<\\/(?:[\\w.-]+:)?name>/i)?.[1];
  const createdBy = request?.match(/<(?:[\\w.-]+:)?createdBy>([^<]*)<\\/(?:[\\w.-]+:)?createdBy>/i)?.[1];
  if (!request || name == null || createdBy == null || /&/.test(name)) {
    return res.status(400).type("application/xml").send('<soap:Fault xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><faultcode>soap:Client</faultcode><faultstring>Invalid CreateMissionRequest</faultstring></soap:Fault>');
  }
  try {
    const mission = await createMission(pool, { name, createdBy });
    res.type("application/xml").send(`<?xml version="1.0" encoding="UTF-8"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body><CreateMissionResponse xmlns="urn:uav:mission"><id>${mission.id}</id><name>${xmlEscape(mission.name)}</name><status>${xmlEscape(mission.status)}</status></CreateMissionResponse></soap:Body></soap:Envelope>`);
  } catch (error) {
    const status = error.status || 503;
    res.status(status).type("application/xml").send(`<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body><soap:Fault><faultcode>soap:${status === 400 ? "Client" : "Server"}</faultcode><faultstring>${xmlEscape(error.status ? error.message : "Database unavailable")}</faultstring></soap:Fault></soap:Body></soap:Envelope>`);
  }
});

app.get("/api/weather", requireRole("viewer", "operator", "admin"), async (req, res) => {
  const latitude = Number(req.query.latitude ?? 39.93);
  const longitude = Number(req.query.longitude ?? 32.86);
  if (!Number.isFinite(latitude) || latitude < -90 || latitude > 90 || !Number.isFinite(longitude) || longitude < -180 || longitude > 180) {
    return res.status(400).json({ error: "Valid latitude and longitude are required" });
  }
  const url = new URL("https://api.open-meteo.com/v1/forecast");
  url.searchParams.set("latitude", String(latitude));
  url.searchParams.set("longitude", String(longitude));
  url.searchParams.set("current", "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code");
  url.searchParams.set("timezone", "auto");
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error(`Open-Meteo HTTP ${response.status}`);
    const data = await response.json();
    res.json({ source: "Open-Meteo", latitude: data.latitude, longitude: data.longitude, current: data.current, current_units: data.current_units });
  } catch (error) {
    console.error("Weather request failed:", error);
    res.status(503).json({ error: "Weather service unavailable" });
  }
});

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
