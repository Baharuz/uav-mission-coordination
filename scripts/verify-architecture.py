#!/usr/bin/env python3
"""Check the six-layer demo against a seeded, disposable database and RabbitMQ vhost."""

from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_UP
from json import dumps, loads
from os import environ
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4
from xml.etree import ElementTree as XML


GATEWAY = environ.get("GATEWAY_URL", "http://127.0.0.1:3000")
CAMEL = environ.get("CAMEL_URL", "http://127.0.0.1:8081")
BROKER = environ.get("RABBITMQ_MANAGEMENT_URL", "http://127.0.0.1:15672")
VHOST = quote(environ.get("RABBITMQ_VHOST", "/"), safe="")
VIEWER = environ["VIEWER_API_KEY"]
OPERATOR = environ["OPERATOR_API_KEY"]
ADMIN = environ["ADMIN_API_KEY"]
SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
FLEET = "urn:uav:integration"
UDDI = "urn:uddi-org:api_v3"


def request(url, method="GET", body=None, headers=None):
    req = Request(url, data=body, headers=headers or {}, method=method)
    try:
        response = urlopen(req, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        return response.code, response.read()


def api(path, expected=200, *, method="GET", key=VIEWER, payload=None):
    data = dumps(payload).encode() if payload is not None else None
    status, body = request(GATEWAY + "/api" + path, method, data,
                           {"x-api-key": key, "Content-Type": "application/json"})
    assert status == expected, (method, path, expected, status, body)
    return loads(body) if body else None


def rabbit(path, payload):
    user = environ.get("RABBITMQ_USER", "guest")
    password = environ.get("RABBITMQ_PASSWORD", "guest")
    auth = b64encode(f"{user}:{password}".encode()).decode()
    status, body = request(BROKER + "/api/" + path, "POST", dumps(payload).encode(),
                           {"Authorization": f"Basic {auth}", "Content-Type": "application/json"})
    assert status == 200, (path, status, body)
    return loads(body)


def publish(payload):
    result = rabbit(f"exchanges/{VHOST}/uav.telemetry/publish", {
        "properties": {"content_type": "application/json"},
        "routing_key": "telemetry.reading",
        "payload": dumps(payload),
        "payload_encoding": "string",
    })
    assert result["routed"]


def eventually(check):
    deadline = monotonic() + 10
    while monotonic() < deadline:
        result = check()
        if result:
            return result
        sleep(0.15)
    raise AssertionError("Asynchronous verification timed out")


def envelope(content):
    return f'<s:Envelope xmlns:s="{SOAP}"><s:Body>{content}</s:Body></s:Envelope>'.encode()


def soap(path, content, expected=200, key=VIEWER):
    status, body = request(CAMEL + path, "POST", envelope(content),
                           {"Content-Type": "text/xml", "x-api-key": key})
    assert status == expected, (path, status, body)
    return XML.fromstring(body)


def assert_fleet_consistency():
    rest = api("/fleet")
    soap_response = soap("/soap/fleet", f'<GetFleet xmlns="{FLEET}"/>')
    soap_rows = [
        {field.attrib["name"]: None if field.attrib.get("null") == "true" else (field.text or "")
         for field in drone.findall(f"{{{FLEET}}}Field")}
        for drone in soap_response.findall(f".//{{{FLEET}}}Drone")
    ]
    expected_soap = [
        {name: dumps(value) if isinstance(value, bool) else str(value) if value is not None else None
         for name, value in drone.items()}
        for drone in rest
    ]
    assert soap_rows == expected_soap, "SOAP GetFleet differs from REST /api/fleet"

    expected_grpc = [{
        "id": int(row["id"]),
        "name": row["name"],
        "status": row["status"],
        "battery": row["battery_percent"],
        "altitude": int(Decimal(row["altitude_m"] or "0").to_integral_value(rounding=ROUND_HALF_UP)),
    } for row in rest]
    assert api("/drones") == expected_grpc, "gRPC GetDrones projection differs from REST /api/fleet"
    for drone in expected_grpc:
        assert api(f"/drones/{drone['id']}") == drone, "GetDroneById differs from GetDrones"
    api("/drones/0", expected=400)
    api("/drones/4294967297", expected=400)
    api("/drones/2147483647", expected=404)
    api("/drones/1", key="", expected=401)
    return len(rest)


def main():
    users = api("/users", key=ADMIN)
    actor = next(int(user["id"]) for user in users if user["role"] == "operator")
    api("/users", 403)
    api("/alerts")
    drone = next(row for row in api("/fleet") if row["available"])
    drone_id = int(drone["id"])

    def create():
        body = {"name": f"Architecture check {uuid4().hex[:8]}", "createdBy": actor}
        return api("/missions", 201, method="POST", key=OPERATOR, payload=body)["id"]

    def assign(mission):
        api(f"/missions/{mission}/assign", 204, method="POST", key=OPERATOR,
            payload={"droneId": drone_id, "operatorId": actor})

    def history(mission):
        rows = api(f"/missions/{mission}/history")
        statuses = [row["new_status"] for row in rows]
        assert [row["previous_status"] for row in rows] == [None, *statuses[:-1]]
        return statuses

    def activate(mission):
        return request(GATEWAY + f"/api/missions/{mission}/status", "PATCH", b'{"status":"active"}',
                       {"x-api-key": OPERATOR, "Content-Type": "application/json"})[0]

    api("/missions", 403, method="POST", payload={"name": "Read-only", "createdBy": actor})
    api("/missions", 400, method="POST", key=OPERATOR, payload={"name": " ", "createdBy": actor})
    first, second = create(), create()
    api(f"/missions/{first}/complete", 409, method="POST", key=OPERATOR)
    assert activate(first) == 409
    assert history(first) == ["planned"]
    assign(first)
    api(f"/missions/{first}/assign", 409, method="POST", key=OPERATOR,
        payload={"droneId": drone_id, "operatorId": actor})
    assign(second)
    assert {first, second} <= {row["id"] for row in api("/missions")}
    with ThreadPoolExecutor(max_workers=2) as workers:
        statuses = list(workers.map(activate, (first, second)))
    assert sorted(statuses) == [200, 409], statuses
    winner, loser = (first, second) if statuses[0] == 200 else (second, first)
    api(f"/missions/{winner}/complete", 204, method="POST", key=OPERATOR)
    assert history(winner) == ["planned", "active", "completed"]
    assert activate(winner) == 409
    api(f"/missions/{loser}/cancel", 204, method="POST", key=OPERATOR)
    assert history(loser) == ["planned", "cancelled"]
    third = create()
    assign(third)
    assert activate(third) == 200
    print("Mission lifecycle, permissions, concurrent activation and trigger history: OK")

    try:
        status, contract = request(CAMEL + "/soap/fleet.wsdl")
        assert status == 200
        wsdl = XML.fromstring(contract)
        assert wsdl.tag == "{http://schemas.xmlsoap.org/wsdl/}definitions"
        discovery = soap("/uddi/inquiry", f'<get_serviceDetail xmlns="{UDDI}">'
                         '<serviceKey>uddi:uav.example.test:fleet</serviceKey></get_serviceDetail>')
        assert discovery.find(f".//{{{UDDI}}}accessPoint").text == CAMEL + "/soap/fleet.wsdl"
        count = assert_fleet_consistency()
        fault = soap("/soap/fleet", f'<GetFleet xmlns="{FLEET}"/>', 401, key="invalid")
        assert fault.find(f".//{{{SOAP}}}Fault") is not None
        print("WSDL, UDDI service lookup, SOAP/REST response and SOAP fault: OK")

        reading = {"id": drone_id, "battery": 73, "altitude": 123}
        publish(reading)

        def fleet_updated():
            row = next(item for item in api("/fleet") if int(item["id"]) == drone_id)
            return row["battery_percent"] == 73 and float(row["altitude_m"] or -1) == 123

        eventually(fleet_updated)
        grpc = next(item for item in api("/drones") if item["id"] == drone_id)
        assert (grpc["battery"], grpc["altitude"], grpc["status"]) == (73, 123, "active")
        assert assert_fleet_consistency() == count
        print(f"REST /api/fleet, SOAP GetFleet, gRPC GetDrones: {count} drones match before and after telemetry")
        invalid = {**reading, "battery": 101, "verification": uuid4().hex}
        publish(invalid)

        def invalid_queued():
            messages = rabbit(f"queues/{VHOST}/uav.telemetry.invalid/get", {
                "count": 50, "ackmode": "ack_requeue_true", "encoding": "auto",
            })
            return any(msg["payload"] == dumps(invalid) for msg in messages)

        eventually(invalid_queued)
        assert fleet_updated()
        print(f"RabbitMQ → PostgreSQL → ATLAS / gRPC and invalid queue: OK (mission={third}, drone={drone_id})")
    finally:
        api(f"/missions/{third}/cancel", 204, method="POST", key=OPERATOR)

    assert history(third) == ["planned", "active", "cancelled"]
    assert next(row for row in api("/fleet") if int(row["id"]) == drone_id)["status"] == "idle"
    print("Active cancellation, history and drone release: OK")


if __name__ == "__main__":
    main()
