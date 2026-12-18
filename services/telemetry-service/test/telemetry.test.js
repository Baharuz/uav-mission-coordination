const test = require("node:test");
const assert = require("node:assert/strict");
const grpc = require("@grpc/grpc-js");
const protoLoader = require("@grpc/proto-loader");
const path = require("path");
const { createServer } = require("../server");

test("GetDrones responds through the proto contract", async () => {
  const definition = protoLoader.loadSync(path.join(__dirname, "../telemetry.proto"));
  const telemetry = grpc.loadPackageDefinition(definition).telemetry;
  const server = createServer();
  const port = await new Promise((resolve, reject) =>
    server.bindAsync("127.0.0.1:0", grpc.ServerCredentials.createInsecure(),
      (error, boundPort) => error ? reject(error) : resolve(boundPort)));
  const client = new telemetry.TelemetryService(`127.0.0.1:${port}`, grpc.credentials.createInsecure());
  try {
    const response = await new Promise((resolve, reject) =>
      client.GetDrones({}, { deadline: new Date(Date.now() + 3000) },
        (error, value) => error ? reject(error) : resolve(value)));
    assert.equal(response.drones.length, 3);
    assert.equal(response.drones[0].name, "UAV-01");
    assert.equal(response.drones[0].battery, 85);
  } finally {
    client.close();
    await new Promise(resolve => server.tryShutdown(resolve));
  }
});
