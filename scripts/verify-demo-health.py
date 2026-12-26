#!/usr/bin/env python3
"""Check the deployed ATLAS, gateway roles, Camel and standalone Fleet SOAP."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

gateway = os.getenv("GATEWAY_URL", "http://127.0.0.1:3000")
camel = os.getenv("CAMEL_URL", "http://127.0.0.1:8081")
fleet = os.getenv("FLEET_SOAP_URL", "http://127.0.0.1:8082")
frontend = os.getenv("FRONTEND_URL", "http://127.0.0.1:5173")
viewer = os.environ["VIEWER_API_KEY"]

def request(url, key=None):
    headers = {"x-api-key": key} if key is not None else {}
    try:
        with urlopen(Request(url, headers=headers), timeout=10) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()

def check(url, key=None, expected=200):
    status, body = request(url, key)
    assert status == expected, (url, status, expected)
    return body

def main():
    assert json.loads(check(gateway + "/api/health"))["status"] == "ok"
    check(gateway + "/api/session", expected=401)
    for role in ("viewer", "operator", "admin"):
        assert json.loads(check(gateway + "/api/session", os.environ[role.upper() + "_API_KEY"]))["role"] == role
    check(gateway + "/api/users", viewer, 403)
    check(gateway + "/api/users", os.environ["ADMIN_API_KEY"])
    status = json.loads(check(gateway + "/api/system/status", viewer))
    expected = {"api-gateway", "mission-service", "grpc-telemetry", "soap-wsdl", "uddi-registry", "rabbitmq"}
    components = {c["id"]: c["status"] for c in status["components"]}
    assert expected <= components.keys(), components
    assert all(components[id] == "online" for id in expected), components
    # Internet access is optional for the local SOA demo.
    assert components['open-meteo'] in ('online', 'offline'), components
    assert status['summary']['total'] == len(components) == 7
    flow = next(f for f in status['flows'] if f['id'] == 'mission-preflight')
    assert [s['componentId'] for s in flow['steps']] == ['api-gateway','open-meteo','mission-service']
    assert flow['status'] == ('online' if components['open-meteo'] == 'online' else 'degraded')
    print('Gateway roles and six local SOA probes: OK. Open-Meteo:', components['open-meteo'])
    assert camel != fleet, "SOAP ports must differ"
    ns = "{http://schemas.xmlsoap.org/wsdl/soap/}"
    for base, path in ((camel, "/soap/fleet.wsdl"), (fleet, "/soap/fleet?wsdl")):
        wsdl = ET.fromstring(check(base + path))
        assert wsdl.find(".//" + ns + "address").attrib["location"] == base + "/soap/fleet"
    print("Two simultaneous WSDL endpoints and advertised addresses: OK")
    page = check(frontend).decode()
    assert '<div id="app">' in page or 'id="app"' in page
    assert "/assets/" in page, "Expected production frontend build"
    print("ATLAS production HTML served: OK (not a browser interaction test)")

if __name__ == "__main__":
    main()
