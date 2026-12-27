from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from lxml import etree

from soap_xml import Contract, FLEET, SOAP, child, envelope, get_http, payload, q, xml

PATH = "/soap/fleet"
UPSTREAM = os.getenv("FLEET_API_URL", "http://127.0.0.1:3000/api/fleet")
FIELDS = (
    ("id", "id"), ("serialNumber", "serial_number"), ("name", "name"),
    ("model", "model"), ("status", "status"), ("batteryPercent", "battery_percent"),
    ("available", "available"), ("latitude", "latitude"), ("longitude", "longitude"),
    ("altitudeM", "altitude_m"), ("lastSeen", "last_seen"),
    ("inAir", "in_air"), ("connected", "connected"),
)


class FleetHandler(BaseHTTPRequestHandler):
    def respond(self, status, data, content_type="text/xml; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def fault(self, kind, code, message):
        fault = etree.Element(q(SOAP, "Fault"))
        etree.SubElement(fault, "faultcode").text = f"soap:{kind}"
        etree.SubElement(fault, "faultstring").text = message
        detail = child(etree.SubElement(fault, "detail"), FLEET, "FleetFault")
        child(detail, FLEET, "code", code)
        self.respond(500, envelope(fault))

    def do_GET(self):
        route = urlsplit(self.path)
        if route.path == PATH and route.query.lower() == "wsdl":
            self.respond(200, self.server.wsdl)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != PATH:
            self.send_error(404)
            return
        contract = self.server.contract
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16384 or self.headers.get_content_type() != "text/xml":
                raise ValueError("Invalid SOAP request body")
            request = payload(self.rfile.read(size))
            if request.tag != q(FLEET, "GetFleetRequest"):
                raise ValueError("Unknown operation")
            if self.headers.get("SOAPAction", "").strip('"') != contract.action:
                raise ValueError("Invalid SOAP action")
            contract.schema.assertValid(request)
        except (ValueError, etree.LxmlError):
            self.fault("Client", "InvalidRequest", "Expected an empty GetFleetRequest and its SOAPAction.")
            return

        api_key = self.headers.get("x-api-key", "")
        if not api_key:
            self.fault("Client", "AccessDenied", "A valid fleet API key is required.")
            return
        try:
            status, data = get_http(UPSTREAM, headers={"x-api-key": api_key})
            if status in (401, 403):
                self.fault("Client", "AccessDenied", "A valid fleet API key is required.")
                return
            if status != 200:
                raise ValueError("Fleet API rejected the request")
            response = etree.Element(q(FLEET, "GetFleetResponse"))
            for source in json.loads(data):
                drone = child(response, FLEET, "drone")
                for wire_name, api_name in FIELDS:
                    value = source.get(api_name)
                    if value is not None:
                        child(drone, FLEET, wire_name, str(value).lower() if isinstance(value, bool) else str(value))
            contract.schema.assertValid(response)
        except (OSError, ValueError, TypeError, AttributeError, HTTPException, etree.LxmlError):
            self.fault("Server", "FleetUnavailable", "The fleet data source is unavailable.")
            return
        self.respond(200, envelope(response))


if __name__ == "__main__":
    port = int(os.getenv("FLEET_SOAP_PORT", os.getenv("SOAP_PORT", "8082")))
    contract = Contract(Path(__file__).with_name("fleet.wsdl").read_bytes())
    contract.address.set("location", os.getenv("FLEET_SOAP_ADDRESS", f"http://127.0.0.1:{port}{PATH}"))
    with ThreadingHTTPServer(("127.0.0.1", port), FleetHandler) as service:
        service.contract = contract
        service.wsdl = xml(contract.root)
        print(f"Fleet SOAP and WSDL listening on 127.0.0.1:{port}", flush=True)
        service.serve_forever()
