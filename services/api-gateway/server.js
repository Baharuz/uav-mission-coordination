
const express = require("express");
const cors = require("cors");
const grpc = require("@grpc/grpc-js");
const protoLoader = require("@grpc/proto-loader");
const path = require("path");
const { createSystemStatusChecker } = require("./system-status");
const { timingSafeEqual } = require("crypto");

require("dotenv").config();

const app = express();
const missionService = process.env.MISSION_SERVICE_URL || "http://127.0.0.1:3001";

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
  process.env.TELEMETRY_GRPC_ADDRESS || "127.0.0.1:50051",
  grpc.credentials.createInsecure()
);

// Health endpoint
app.get("/api/health", (req, res) => {
  res.json({
    status: "ok",
    service: "UAV API Gateway"
  });
});

async function forwardMissionRequest(req, res) {
  const id = req.params.id;
  if (id !== undefined && (!/^[1-9][0-9]*$/.test(id) || !Number.isSafeInteger(Number(id)))) {
    return res.status(400).json({ error: "Valid mission ID is required" });
  }
  try {
    const hasBody = req.method !== "GET" && req.method !== "HEAD" && req.body !== undefined;
    const headers = hasBody ? { "Content-Type": "application/json" } : {};
    if (req.method === "PATCH" && req.body?.overrideWeather === true) {
      headers["x-api-key"] = req.get("x-api-key");
    }
    const response = await fetch(missionService + req.originalUrl.slice("/api".length), {
      method: req.method,
      headers,
      body: hasBody ? JSON.stringify(req.body) : undefined,
      redirect: "error",
      signal: AbortSignal.timeout(8000)
    });
    if (response.status === 204) return res.status(204).end();
    const body = await response.json();
    res.status(response.status).json(body);
  } catch (error) {
    console.error("Mission Service unavailable:", error.name);
    res.status(503).json({ error: "Mission Service unavailable" });
  }
}

const canRead = requireRole("viewer", "operator", "admin");
app.get("/api/weather", canRead, forwardMissionRequest);

const canWrite = requireRole("operator", "admin");
app.get(["/api/fleet", "/api/fleet/:id/telemetry", "/api/missions", "/api/alerts",
  "/api/missions/:id/preflight", "/api/missions/:id/history", "/api/missions/:id/details", "/api/missions/:id/observations", "/api/missions/:id/sitl-grid", "/api/mission-status-history"], canRead, forwardMissionRequest);
app.get("/api/operators", canWrite, forwardMissionRequest);
app.get("/api/session", canRead, (req, res) => res.json({ role: req.role }));
const systemStatus = createSystemStatusChecker({ missionService, telemetryClient });
app.get("/api/system/status", canRead, async (req, res) => res.json(await systemStatus(req.role)));
app.get("/api/users", requireRole("admin"), forwardMissionRequest);
app.post(["/api/missions", "/api/missions/:id/assign", "/api/missions/:id/complete",
  "/api/missions/:id/cancel", "/api/missions/:id/handoffs", "/api/missions/:id/sitl-grid", "/api/alerts/:id/resolve"], canWrite, forwardMissionRequest);
app.patch("/api/missions/:id/status", canWrite, forwardMissionRequest);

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

app.get("/api/drones/:id", canRead, (req, res) => {
  const rawId = req.params.id;
  // DroneIdRequest uses a signed int32. Reject overflow before protobuf can wrap the ID.
  if (!/^[1-9][0-9]*$/.test(rawId) || Number(rawId) > 2147483647) {
    return res.status(400).json({ error: "Valid drone ID is required" });
  }
  const deadline = new Date(Date.now() + 3000);
  telemetryClient.GetDroneById({ id: Number(rawId) }, { deadline }, (error, response) => {
    if (error) {
      if (error.code === grpc.status.NOT_FOUND) {
        return res.status(404).json({ error: "Drone not found" });
      }
      if (error.code === grpc.status.INVALID_ARGUMENT) {
        return res.status(400).json({ error: "Valid drone ID is required" });
      }
      console.error("Telemetry gRPC error:", error.message);
      return res.status(503).json({ error: "Telemetry service unavailable" });
    }
    res.json(response);
  });
});

app.use((error, req, res, next) => {
  if (error.type === "entity.parse.failed" || error.type === "entity.too.large") {
    return res.status(error.status).json({ error: "Invalid JSON request" });
  }
  next(error);
});

const PORT = process.env.PORT || 3000;

app.listen(PORT, () => {
  console.log(`API Gateway running on http://localhost:${PORT}`);
});
