"""Call the fleet WSDL directly or discover it using UDDI v3 SOAP APIs."""
import argparse
import os
from pathlib import Path
from urllib.parse import urlsplit

from lxml import etree

from soap_xml import Contract, FLEET, SOAP, UDDI, child, envelope, get_http, payload, post_soap, q, xml

SERVICE_NAME = "ATLAS Fleet SOAP v1"


def record(folder, name, data):
    if folder:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.xml").write_bytes(data)


def only(parent, path):
    values = parent.findall(path)
    if len(values) != 1:
        raise ValueError(f"Expected exactly one {path}; received {len(values)}")
    return values[0]


def origin(url):
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValueError("Expected an HTTP(S) URL without user information or fragments")
    return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)


def read_wsdl(url, allowed_origin):
    if origin(url) != origin(allowed_origin):
        raise ValueError("WSDL URL does not match the approved fleet origin")
    status, content = get_http(url)
    if status != 200:
        raise ValueError(f"WSDL returned HTTP {status}")
    contract = Contract(content)
    if origin(contract.address.get("location", "")) != origin(allowed_origin):
        raise ValueError("WSDL service address does not match the approved fleet origin")
    return contract


def invoke(contract, output, invalid=False):
    key = os.environ["FLEET_API_KEY"]
    operation = etree.Element(q(FLEET, "GetFleetRequest"))
    if invalid:
        child(operation, FLEET, "unexpected", "invalid request")
    request = envelope(operation)
    name = "invalid" if invalid else "fleet"
    record(output, f"{name}-request", request)
    status, response = post_soap(contract.address.get("location"), contract.action, request,
                                 {"x-api-key": key})
    record(output, f"{name}-response", response)
    result = payload(response)
    if invalid:
        detail = result.find(f"./detail/{q(FLEET, 'FleetFault')}")
        if status != 500 or result.tag != q(SOAP, "Fault") or result.findtext("faultcode") != "soap:Client":
            raise ValueError("Expected HTTP 500 with SOAP Client Fault")
        if detail is None or detail.findtext(q(FLEET, "code")) != "InvalidRequest":
            raise ValueError("Missing InvalidRequest fault detail")
        contract.schema.assertValid(detail)
        print("HTTP 500 · SOAP Client Fault · InvalidRequest")
        return
    if status != 200 or result.tag != q(FLEET, "GetFleetResponse"):
        raise ValueError(f"GetFleet failed (HTTP {status})")
    contract.schema.assertValid(result)
    print(f"HTTP 200 · GetFleetResponse · {len(result)} aircraft")


def uddi_request(url, request, response_name, output=None):
    operation = etree.QName(request).localname
    action = os.getenv("UDDI_SOAP_ACTION_PREFIX", "")
    status, response = post_soap(url, f"{action}{operation}", envelope(request))
    result = payload(response)
    if output:
        # Inquiry is public. Publication envelopes carry an auth token and are never logged.
        record(output, f"uddi-{operation}-request", envelope(request))
        record(output, f"uddi-{operation}-response", response)
    if status != 200 or result.tag != q(UDDI, response_name):
        fault = result.findtext("faultstring") if result.tag == q(SOAP, "Fault") else None
        raise ValueError(f"UDDI {operation} failed (HTTP {status})" + (f": {fault}" if fault else ""))
    return result


def uddi_element(name, **attrs):
    return etree.Element(q(UDDI, name), nsmap={None: UDDI}, **attrs)


def publish(args):
    contract = read_wsdl(args.wsdl, args.fleet_origin)
    request = uddi_element("get_authToken", userID=os.environ["UDDI_USER"],
                           cred=os.environ["UDDI_PASSWORD"])
    auth = uddi_request(args.security, request, "authToken").findtext(q(UDDI, "authInfo"))
    if not auth:
        raise ValueError("Registry did not return a publication token")

    def save(operation, item, detail):
        request = uddi_element(operation)
        child(request, UDDI, "authInfo", auth)
        request.append(item)
        return only(uddi_request(args.publish, request, detail), item.tag)

    business = uddi_element("businessEntity", businessKey="")
    child(business, UDDI, "name", args.business_name)
    business = save("save_business", business, "businessDetail")
    model = uddi_element("tModel", tModelKey="")
    child(model, UDDI, "name", "ATLAS FleetSoapBinding v1")
    overview = child(model, UDDI, "overviewDoc")
    child(overview, UDDI, "overviewURL", args.wsdl, useType="wsdlDeployment")
    model = save("save_tModel", model, "tModelDetail")

    service = uddi_element("businessService", businessKey=business.get("businessKey"), serviceKey="")
    child(service, UDDI, "name", args.service_name)
    binding = child(child(service, UDDI, "bindingTemplates"), UDDI, "bindingTemplate", bindingKey="")
    child(binding, UDDI, "accessPoint", contract.address.get("location"), useType="endPoint")
    instances = child(binding, UDDI, "tModelInstanceDetails")
    child(instances, UDDI, "tModelInstanceInfo", tModelKey=model.get("tModelKey"))
    service = save("save_service", service, "serviceDetail")
    record(args.output, "uddi-published-service", xml(service))
    record(args.output, "uddi-published-tmodel", xml(model))
    print(f"Published serviceKey={service.get('serviceKey')} tModelKey={model.get('tModelKey')}")


def discover(args):
    lookup = uddi_element("find_service")
    qualifiers = child(lookup, UDDI, "findQualifiers")
    child(qualifiers, UDDI, "findQualifier", "uddi:uddi.org:findqualifier:exactmatch")
    child(lookup, UDDI, "name", args.service_name)
    services = uddi_request(args.inquiry, lookup, "serviceList", args.output)
    found = only(services, f"./{q(UDDI, 'serviceInfos')}/{q(UDDI, 'serviceInfo')}")
    if found.findtext(q(UDDI, "name")) != args.service_name:
        raise ValueError("Registry returned a different service")
    service_key = found.get("serviceKey")
    if not service_key:
        raise ValueError("Registry result has no serviceKey")

    request = uddi_element("get_serviceDetail")
    child(request, UDDI, "serviceKey", service_key)
    detail = uddi_request(args.inquiry, request, "serviceDetail", args.output)
    service = only(detail, q(UDDI, "businessService"))
    if service.get("serviceKey") != service_key:
        raise ValueError("Registry service key mismatch")
    binding = only(service, f"./{q(UDDI, 'bindingTemplates')}/{q(UDDI, 'bindingTemplate')}")
    point = only(binding, q(UDDI, "accessPoint"))
    if point.get("useType") != "endPoint" or not point.text:
        raise ValueError("Registry binding has no direct endpoint")
    model_info = only(binding, f"./{q(UDDI, 'tModelInstanceDetails')}/{q(UDDI, 'tModelInstanceInfo')}")
    model_key = model_info.get("tModelKey")
    if not model_key:
        raise ValueError("Registry binding has no tModel key")
    request = uddi_element("get_tModelDetail")
    child(request, UDDI, "tModelKey", model_key)
    detail = uddi_request(args.inquiry, request, "tModelDetail", args.output)
    model = only(detail, q(UDDI, "tModel"))
    if model.get("tModelKey") != model_key:
        raise ValueError("Registry tModel key mismatch")
    wsdl = only(model, f"./{q(UDDI, 'overviewDoc')}/{q(UDDI, 'overviewURL')}[@useType='wsdlDeployment']")
    contract = read_wsdl(wsdl.text or "", args.fleet_origin)
    if contract.address.get("location") != point.text:
        raise ValueError("UDDI endpoint does not match the WSDL address")
    print(f"Discovered {service_key}\nWSDL {wsdl.text}\nVerified endpoint {point.text}")
    invoke(contract, args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("call", "publish", "discover"):
        command = modes.add_parser(mode)
        command.add_argument("--output", type=Path)
        command.add_argument("--fleet-origin", default="http://127.0.0.1:8082")
        if mode != "discover":
            command.add_argument("--wsdl", default="http://127.0.0.1:8082/soap/fleet?wsdl")
        if mode != "call":
            command.add_argument("--service-name", default=SERVICE_NAME)
        if mode == "publish":
            command.add_argument("--security", required=True)
            command.add_argument("--publish", required=True)
            command.add_argument("--business-name", default="ATLAS UAV Coordination")
        elif mode == "discover":
            command.add_argument("--inquiry", required=True)
        else:
            command.add_argument("--invalid", action="store_true")
    args = parser.parse_args()
    if args.mode == "publish":
        publish(args)
    elif args.mode == "discover":
        discover(args)
    else:
        invoke(read_wsdl(args.wsdl, args.fleet_origin), args.output, args.invalid)


if __name__ == "__main__":
    main()
