"""Checks for the decision service: logic rules and HTTP behaviour.

Run: python3 verify.py [--json out.json]
"""
import argparse
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import server
from decision import (
    DecisionError,
    Progress,
    Vehicle,
    VersionConflict,
    candidate_vehicles,
    decide,
    extract_partial_work,
    grant_authority,
)

NOW = datetime(2026, 12, 19, 8, 0, tzinfo=timezone.utc)
CELLS = ("c1", "c2", "c3", "c4", "c5", "c6")
RESULTS = []


def check(name, condition, detail=""):
    RESULTS.append({"check": name, "passed": bool(condition), "detail": detail})
    print(f"{'PASS' if condition else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def fleet():
    """Three vehicles: one flying the mission and two possible successors."""
    return [
        Vehicle("UAV-001", battery_percent=58.0, uncertainty_m=0.21, distance_to_next_cell_m=1.0, distance_home_m=9.6),
        Vehicle("UAV-002", battery_percent=74.0, uncertainty_m=0.18, distance_to_next_cell_m=4.2, distance_home_m=10.2),
        Vehicle("UAV-003", battery_percent=41.0, uncertainty_m=0.16, distance_to_next_cell_m=6.4, distance_home_m=6.3),
    ]


def logic_checks():
    progress = Progress("mission-3", CELLS, {"c1": "UAV-001", "c2": "UAV-001", "c3": "UAV-002"})
    remaining = extract_partial_work(progress, "UAV-001")
    check("partial work keeps unvisited cells", remaining == ["c4", "c5", "c6"], f"{remaining}")

    # A cell claimed by the failing vehicle but never visited must stay in the list.
    claimed = Progress("mission-3", CELLS, {"c1": "UAV-001", "c2": "UAV-001"})
    check(
        "claimed but unvisited cell stays owed",
        extract_partial_work(claimed, "UAV-001") == ["c3", "c4", "c5", "c6"],
    )

    candidates = candidate_vehicles(fleet(), "UAV-001", 3)
    check("successor chosen by battery margin", [c.name for c in candidates] == ["UAV-002", "UAV-003"],
          f"{[c.name for c in candidates]}")

    weak = [Vehicle("UAV-002", 25.0, 0.2, 4.0, 10.0), Vehicle("UAV-003", 90.0, 1.4, 4.0, 6.0)]
    check("low battery and bad position are filtered", candidate_vehicles(weak, "UAV-001", 3) == [])

    decision = decide(progress, "UAV-001", fleet(), 0, NOW)
    check("handoff decision is issued", decision.outcome == "handoff", decision.outcome)
    check("authority starts at version 1", decision.authority.version == 1)
    check("lease is bounded", decision.authority.lease_expires_at - decision.authority.granted_at
          == timedelta(seconds=90))
    check("successor owns the authority", decision.authority.holder == decision.successor.name == "UAV-002")

    second = decide(progress, "UAV-001", fleet(), decision.authority.version, NOW)
    check("next handoff increments the version", second.authority.version == 2)

    check("expired lease is detectable", decision.authority.expired(NOW + timedelta(seconds=91)))
    check("fresh lease is still valid", not decision.authority.expired(NOW + timedelta(seconds=10)))

    blocked = decide(progress, "UAV-001", [fleet()[0]], 0, NOW)
    check("no candidate ends in timeout", blocked.outcome == "timeout" and blocked.successor is None,
          blocked.reason or "")

    try:
        decide(progress, "UAV-999", fleet(), 0, NOW)
    except DecisionError:
        check("unknown vehicle is rejected", True)
    else:
        check("unknown vehicle is rejected", False)

    try:
        grant_authority("mission-3", -1, "UAV-002", NOW)
    except VersionConflict:
        check("negative version is rejected", True)
    else:
        check("negative version is rejected", False)


def http_checks():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    server.VERSIONS.clear()

    def call(path, payload=None, key=server.API_KEY):
        data = None if payload is None else json.dumps(payload).encode()
        request = Request(base + path, data=data, method="POST" if data else "GET")
        request.add_header("Content-Type", "application/json")
        if key:
            request.add_header("x-api-key", key)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    status, body = call("/health", None, None)
    check("health needs no key", status == 200 and body["status"] == "ok")

    payload = {
        "missionId": "mission-3",
        "cells": list(CELLS),
        "visited": {"c1": "UAV-001", "c2": "UAV-001"},
        "failingVehicle": "UAV-001",
        "vehicles": [
            {"name": "UAV-001", "batteryPercent": 58, "uncertaintyM": 0.21,
             "distanceToNextCellM": 1.0, "distanceHomeM": 9.6},
            {"name": "UAV-002", "batteryPercent": 74, "uncertaintyM": 0.18,
             "distanceToNextCellM": 4.2, "distanceHomeM": 10.2},
            {"name": "UAV-003", "batteryPercent": 41, "uncertaintyM": 0.16,
             "distanceToNextCellM": 6.4, "distanceHomeM": 6.3},
        ],
        "currentVersion": 0,
    }

    status, body = call("/decide", payload, key=None)
    check("missing key is refused", status == 403, str(status))

    status, body = call("/decide", payload)
    check("first handoff accepted", status == 200 and body["outcome"] == "handoff", str(status))
    check("response names the successor", body.get("successor") == "UAV-002")
    check("response carries version 1", body["authority"]["version"] == 1)
    check("remaining cells returned", body["remainingCells"] == ["c3", "c4", "c5", "c6"])

    status, body = call("/decide", payload)
    check("stale version is a conflict", status == 409, f"{status} {body.get('error')}")

    payload["currentVersion"] = 1
    payload["failingVehicle"] = "UAV-002"
    status, body = call("/decide", payload)
    check("second handoff moves to version 2", status == 200 and body["authority"]["version"] == 2, str(status))

    payload["failingVehicle"] = "UAV-999"
    payload["currentVersion"] = 2
    status, body = call("/decide", payload)
    check("unknown vehicle is a bad request", status == 400, str(status))

    payload.pop("failingVehicle")
    status, body = call("/decide", payload, key=None)
    check("unauthenticated bad request still refused", status == 403, str(status))

    httpd.shutdown()
    thread.join(timeout=5)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json")
    args = parser.parse_args()
    logic_checks()
    http_checks()
    passed = sum(1 for item in RESULTS if item["passed"])
    print(f"\n{passed}/{len(RESULTS)} kontrol geçti")
    if args.json:
        with open(args.json, "w") as handle:
            json.dump({"checks": RESULTS, "passed": passed, "total": len(RESULTS)}, handle, indent=2)
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
