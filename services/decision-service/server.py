"""HTTP wrapper around the handoff decision logic.

Run with `python3 server.py` (stdlib only). The service is read-only with
respect to the database: it answers a decision request and keeps the authority
version of each mission in memory for the lifetime of the process.
"""
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from urllib.parse import urlsplit

from decision import (
    DecisionError,
    Progress,
    Vehicle,
    VersionConflict,
    decide,
)

API_KEY = os.getenv("DECISION_API_KEY", "local-dev-key")
PORT = int(os.getenv("DECISION_PORT", "3011"))
MAX_BODY_BYTES = 1_000_000
VERSIONS: dict[str, int] = {}


class Handler(BaseHTTPRequestHandler):
    server_version = "decision-service/1"

    def respond(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        if self.headers.get("x-api-key") != API_KEY:
            self.respond(403, {"error": "operator key required"})
            return False
        return True

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            self.respond(200, {"status": "ok", "missions": len(VERSIONS)})
            return
        self.respond(404, {"error": "not found"})

    def do_POST(self):
        path = urlsplit(self.path).path
        if path != "/decide":
            self.respond(404, {"error": "not found"})
            return
        if not self.authorized():
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY_BYTES:
            self.respond(413, {"error": f"body larger than {MAX_BODY_BYTES} bytes"})
            return
        try:
            request = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self.respond(400, {"error": "body is not JSON"})
            return
        try:
            progress, failing, vehicles, current_version = parse_request(request)
        except (KeyError, TypeError, ValueError) as error:
            self.respond(400, {"error": f"invalid request: {error}"})
            return

        known = VERSIONS.get(progress.mission_id, 0)
        if current_version != known:
            self.respond(409, {
                "error": "authority version conflict",
                "expected": known,
                "received": current_version,
            })
            return

        try:
            decision = decide(progress, failing, vehicles, current_version, datetime.now(timezone.utc))
        except VersionConflict as error:
            self.respond(409, {"error": str(error)})
            return
        except DecisionError as error:
            self.respond(400, {"error": str(error)})
            return

        if decision.authority is not None:
            VERSIONS[progress.mission_id] = decision.authority.version
        self.respond(200, decision.as_dict())


def parse_request(request):
    """Turn JSON into typed inputs, rejecting malformed fields early."""
    progress = Progress(
        mission_id=str(request["missionId"]),
        cells=tuple(str(cell) for cell in request["cells"]),
        visited={str(cell): str(owner) for cell, owner in request.get("visited", {}).items()},
    )
    vehicles = [
        Vehicle(
            name=str(item["name"]),
            battery_percent=float(item["batteryPercent"]),
            uncertainty_m=float(item["uncertaintyM"]),
            distance_to_next_cell_m=float(item["distanceToNextCellM"]),
            distance_home_m=float(item["distanceHomeM"]),
        )
        for item in request["vehicles"]
    ]
    for item in vehicles:
        if not 0.0 <= item.battery_percent <= 100.0:
            raise ValueError(f"battery outside 0..100 for {item.name}")
        if item.uncertainty_m < 0.0 or item.distance_to_next_cell_m < 0.0 or item.distance_home_m < 0.0:
            raise ValueError(f"negative distance or uncertainty for {item.name}")
    current_version = int(request.get("currentVersion", 0))
    if current_version < 0:
        raise ValueError("currentVersion cannot be negative")
    return progress, str(request["failingVehicle"]), vehicles, current_version


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"decision-service on http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
