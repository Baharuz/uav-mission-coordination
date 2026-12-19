"""Task 6.2: stress and misuse checks for the decision service.

The service must stay correct when it is used badly: many callers racing for the
same mission, oversized or broken bodies, impossible values, and long missions.
Correct here means one owner per version, a clear refusal for bad input, and a
latency that stays usable.

Run: python3 stress.py [--json out.json]
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
import json
import statistics
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import server

RESULTS = []


def record(name, passed, detail=""):
    RESULTS.append({"check": name, "passed": bool(passed), "detail": detail})
    print(f"{'PASS' if passed else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def vehicle(name, battery=70.0, uncertainty=0.2, to_cell=4.0, home=8.0):
    return {"name": name, "batteryPercent": battery, "uncertaintyM": uncertainty,
            "distanceToNextCellM": to_cell, "distanceHomeM": home}


def payload(cells=("c1", "c2", "c3", "c4", "c5", "c6"), visited=None, version=0, failing="UAV-001"):
    return {
        "missionId": "mission-3",
        "cells": list(cells),
        "visited": visited or {"c1": "UAV-001"},
        "failingVehicle": failing,
        "vehicles": [vehicle("UAV-001"), vehicle("UAV-002"), vehicle("UAV-003")],
        "currentVersion": version,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json")
    args = parser.parse_args()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"

    def call(body, timeout=10):
        request = Request(base + "/decide", data=body, method="POST")
        request.add_header("Content-Type", "application/json")
        request.add_header("x-api-key", server.API_KEY)
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    # --- 25 callers race for the same mission and version -------------------
    server.VERSIONS.clear()
    racing = json.dumps(payload()).encode()
    with ThreadPoolExecutor(max_workers=25) as pool:
        outcomes = list(pool.map(lambda _: call(racing)[0], range(25)))
    accepted = outcomes.count(200)
    conflicts = outcomes.count(409)
    record("yarış: yalnız bir devir kabul edildi", accepted == 1, f"{accepted} kabul")
    record("yarış: kalanlar çakışma aldı", conflicts == 24, f"{conflicts} çakışma")
    record("yarış: tek sahip", server.VERSIONS.get("mission-3") == 1, f"sürüm {server.VERSIONS.get('mission-3')}")

    # --- latency on a normal request ---------------------------------------
    timings = []
    for index in range(30):
        server.VERSIONS.clear()
        start = time.perf_counter()
        status, _ = call(json.dumps(payload(version=0)).encode())
        timings.append((time.perf_counter() - start) * 1000)
        if status != 200:
            record("gecikme: istek kabul edildi", False, f"{status}")
            break
    p50 = statistics.median(timings)
    p95 = sorted(timings)[int(0.95 * len(timings)) - 1]
    record("gecikme: p95 200 ms altında", p95 < 200, f"p50 {p50:.1f} ms, p95 {p95:.1f} ms")

    # --- broken bodies ------------------------------------------------------
    status, _ = call(b"{not json}")
    record("bozuk gövde 400", status == 400, str(status))

    missing = {key: value for key, value in payload().items() if key != "vehicles"}
    status, _ = call(json.dumps(missing).encode())
    record("eksik alan 400", status == 400, str(status))

    bad_battery = payload()
    bad_battery["vehicles"][1]["batteryPercent"] = -5
    status, _ = call(json.dumps(bad_battery).encode())
    record("negatif batarya 400", status == 400, str(status))

    bad_uncertainty = payload()
    bad_uncertainty["vehicles"][2]["uncertaintyM"] = -1
    status, _ = call(json.dumps(bad_uncertainty).encode())
    record("negatif belirsizlik 400", status == 400, str(status))

    huge = json.dumps(payload()).encode() + b" " * server.MAX_BODY_BYTES
    status, _ = call(huge)
    record("aşırı büyük gövde 413", status == 413, str(status))

    # --- long mission and empty mission ------------------------------------
    server.VERSIONS.clear()
    large = payload(cells=[f"c{index}" for index in range(200)])
    start = time.perf_counter()
    status, body = call(json.dumps(large).encode())
    elapsed = (time.perf_counter() - start) * 1000
    record("200 hücreli görev kabul edildi", status == 200 and len(body["remainingCells"]) == 199,
           f"{status}, {elapsed:.1f} ms")

    server.VERSIONS.clear()
    status, body = call(json.dumps(payload(cells=("c1",))).encode())
    record("boş kalan iş tamam döner", status == 200 and body["outcome"] == "complete", body.get("outcome", ""))

    passed = sum(1 for item in RESULTS if item["passed"])
    print(f"\n{passed}/{len(RESULTS)} stres kontrolü geçti")

    if args.json:
        with open(args.json, "w") as handle:
            json.dump({"passed": passed, "total": len(RESULTS), "checks": RESULTS,
                       "latency": {"p50_ms": round(p50, 2), "p95_ms": round(p95, 2),
                                   "samples": len(timings)}}, handle, indent=2)
    httpd.shutdown()
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
