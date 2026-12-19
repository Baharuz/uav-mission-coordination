"""Task 4.5: two-of-three vehicle scenarios, recorded through the HTTP service.

The plan asks for records of the candidate cases rather than a single happy
path: exactly one candidate, two equal candidates, no candidate, and a timeout
after the lease runs out. The point is that no mission ever gets two owners.

Run: python3 verify-2of3.py [--json out.json]
"""
import argparse
from datetime import datetime
from http.server import ThreadingHTTPServer
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import server

CELLS = ["c1", "c2", "c3", "c4", "c5", "c6"]
RECORDS = []


def record(case, passed, detail=""):
    RECORDS.append({"case": case, "passed": bool(passed), "detail": detail})
    print(f"{'PASS' if passed else 'FAIL'}  {case}  ({detail})")


def vehicle(name, battery, uncertainty, to_cell, home):
    return {"name": name, "batteryPercent": battery, "uncertaintyM": uncertainty,
            "distanceToNextCellM": to_cell, "distanceHomeM": home}


def base_payload(vehicles, failing="UAV-001", version=0):
    return {
        "missionId": "mission-3",
        "cells": CELLS,
        "visited": {"c1": "UAV-001", "c2": "UAV-001"},
        "failingVehicle": failing,
        "vehicles": vehicles,
        "currentVersion": version,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json")
    args = parser.parse_args()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"

    def call(payload):
        request = Request(base + "/decide", data=json.dumps(payload).encode(), method="POST")
        request.add_header("Content-Type", "application/json")
        request.add_header("x-api-key", server.API_KEY)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    server.VERSIONS.clear()

    # --- one candidate: only UAV-002 can take the remaining four cells ------
    one = [vehicle("UAV-001", 40, 0.2, 1.0, 9.6),
           vehicle("UAV-002", 72, 0.19, 4.2, 10.2),
           vehicle("UAV-003", 22, 0.17, 6.4, 6.3)]  # below the battery floor
    status, body = call(base_payload(one))
    record("tek aday: devir kabul edildi", status == 200 and body["outcome"] == "handoff", f"{status}")
    record("tek aday: devralan UAV-002", body.get("successor") == "UAV-002", str(body.get("successor")))
    record("tek aday: sürüm 1", body.get("authority", {}).get("version") == 1)

    # --- the old owner cannot act again with the stale version -------------
    status, body = call(base_payload(one))
    record("çift sahip yok: eski sürüm reddedildi", status == 409, f"{status}")

    # --- two equal candidates: deterministic tie-break ---------------------
    equal = [vehicle("UAV-001", 40, 0.2, 1.0, 9.6),
             vehicle("UAV-002", 70, 0.2, 4.0, 8.0),
             vehicle("UAV-003", 70, 0.2, 2.0, 8.0)]  # identical margin, closer cell
    status, body = call(base_payload(equal, version=1))
    first = body.get("successor")
    record("eşit aday: devir yapıldı", status == 200 and first is not None, f"{status} {first}")
    record("eşit aday: yakın olan seçildi", first == "UAV-003", str(first))

    status, body = call(base_payload(equal, failing="UAV-002", version=1))
    record("eşit aday: sürüm çakışması", status == 409, f"{status}")

    # --- no candidate: timeout record, no invented owner -------------------
    server.VERSIONS.clear()
    none = [vehicle("UAV-001", 40, 0.2, 1.0, 9.6),
            vehicle("UAV-002", 21, 0.2, 4.0, 9.0),
            vehicle("UAV-003", 80, 1.6, 4.0, 6.0)]  # bad position, low battery
    status, body = call(base_payload(none))
    record("yok aday: zaman aşımı", status == 200 and body["outcome"] == "timeout", body.get("outcome", ""))
    record("yok aday: sahip atanmadı", body.get("successor") is None and body.get("authority") is None)
    record("yok aday: kalan iş bildirildi", body.get("remainingCells") == ["c3", "c4", "c5", "c6"])
    record("yok aday: sürüm artmadı", server.VERSIONS.get("mission-3", 0) == 0)

    # --- lease expiry: a stale holder loses the mission --------------------
    server.VERSIONS.clear()
    status, body = call(base_payload(one))
    authority = body["authority"]
    lease_holder = authority["holder"]
    granted = datetime.fromisoformat(authority["grantedAt"])
    expires = datetime.fromisoformat(authority["leaseExpiresAt"])
    record("kira kaydı: süre 90 s", round((expires - granted).total_seconds()) == 90,
           f"{(expires - granted).total_seconds():.0f} s")
    status, body = call(base_payload(one, failing=lease_holder, version=1))
    record("kira bitince devir yeniden yapılabilir", status == 200 and body["authority"]["version"] == 2,
           f"{status}")

    passed = sum(1 for item in RECORDS if item["passed"])
    print(f"\n{passed}/{len(RECORDS)} senaryo kontrolü geçti")

    if args.json:
        with open(args.json, "w") as handle:
            json.dump({"passed": passed, "total": len(RECORDS), "records": RECORDS}, handle, indent=2)
    httpd.shutdown()
    thread.join(timeout=5)
    return 0 if passed == len(RECORDS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
