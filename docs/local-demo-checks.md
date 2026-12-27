# ATLAS local demo checks

**For an existing presentation database**, run `./scripts/check-presentation.sh`
after startup. This checks ATLAS, both WSDLs, SOAP calls and faults, UDDI,
the gRPC fleet, the Open-Meteo response and the schema used by Mission Service.
It reads local service configuration without printing credentials. Its database
constraint probes run in a transaction that rolls back. PostgreSQL identity
sequences can advance. The weather check needs internet access.

## Full integration test (disposable data only)

Use a disposable seeded PostgreSQL database and isolated RabbitMQ broker/vhost, not production data. Node 22.18+ or 24.12+, Python 3, Java 21, Maven and RabbitMQ Management are required. See the [main README](../README.md) and [architecture guide](architecture.md) for setup and migrations (this branch uses 007 for mission history, 008 for PX4, and 009 for optional worker event IDs). Do not apply migrations from a different branch.

From the repository root:

```sh
(cd frontend && npm ci && npm run build)
(cd services/api-gateway && npm ci && npm run build)
(cd services/mission-service && npm ci && npm test)
(cd services/telemetry-service && npm ci)
python3 -m pip install -r services/fleet-soap/requirements.txt
mvn -f services/integration-service/pom.xml verify
```

Gateway build is a JavaScript syntax check; it has no bundling stage. Start the mission service, telemetry service, API gateway, RabbitMQ and Camel as described in the main README. In separate terminals start the production UI and independent SOAP:
```sh
(cd frontend && npm run preview -- --host 127.0.0.1 --port 5173 --strictPort)
(cd services/fleet-soap && FLEET_SOAP_PORT=8082 python3 server.py)
```

Camel uses 8081, independent Fleet SOAP uses 8082, Gateway uses 3000, Mission Service 3001, gRPC 50051, telemetry HTTP 50052. If Gateway uses a non-default frontend origin, configure it to match the preview URL.

Export the three demo API keys from your local environment and run:
```sh
python3 scripts/verify-demo-health.py
FLEET_API_KEY="$VIEWER_API_KEY" python3 services/fleet-soap/client.py call
FLEET_API_KEY="$VIEWER_API_KEY" python3 services/fleet-soap/client.py call --invalid
python3 scripts/verify-architecture.py
```

The checks cover production HTML, roles, live health probes, simultaneous WSDL addresses, Python SOAP calls and faults, Camel SOAP/REST/gRPC consistency, UDDI lookup, mission procedures and history, RabbitMQ routing and invalid messages. The existing architecture test modifies demo data. Actual browser interaction and external jUDDI publication require separate checks. A green health probe alone does not prove message delivery; the architecture test verifies the real flows.

The [Ubuntu demo log](validation/ubuntu-atlas-demo.txt) records the current successful run.
The [external jUDDI log](validation/juddi-external.txt) records publication, discovery and the resulting Fleet SOAP call.
