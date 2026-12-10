from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from lxml import etree

SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
FLEET = "urn:uav:mission-coordination:fleet:v1"
WSDL = "http://schemas.xmlsoap.org/wsdl/"
WSDL_SOAP = "http://schemas.xmlsoap.org/wsdl/soap/"
XSD = "http://www.w3.org/2001/XMLSchema"
UDDI = "urn:uddi-org:api_v3"
MAX_XML = 4 * 1024 * 1024


def q(ns, name):
    return f"{{{ns}}}{name}"


def child(parent, ns, name, value=None, **attrs):
    element = etree.SubElement(parent, q(ns, name), **attrs)
    element.text = value
    return element


def xml(element):
    return etree.tostring(element, encoding="UTF-8", xml_declaration=True, pretty_print=True)


def parse(data):
    if len(data) > MAX_XML:
        raise ValueError("XML exceeds size limit")
    root = etree.fromstring(data, parser=etree.XMLParser(resolve_entities=False, no_network=True))
    if root.getroottree().docinfo.doctype:
        raise ValueError("DTD is not permitted")
    return root


def envelope(payload):
    root = etree.Element(q(SOAP, "Envelope"), nsmap={"soap": SOAP, "f": FLEET})
    child(root, SOAP, "Body").append(payload)
    return xml(root)


def payload(data):
    root = parse(data)
    body = root.find(q(SOAP, "Body"))
    if root.tag != q(SOAP, "Envelope") or body is None or len(body) != 1:
        raise ValueError("Expected a SOAP 1.1 envelope with one body element")
    return body[0]


class RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def get_http(url, data=None, headers=None):
    request = Request(url, data, headers or {})
    try:
        response = build_opener(RejectRedirect()).open(request, timeout=8)
    except HTTPError as error:
        response = error
    with response:
        content = response.read(MAX_XML + 1)
        if len(content) > MAX_XML:
            raise HTTPException("HTTP body exceeds size limit")
        return response.status, content


def post_soap(url, action, body, headers=None):
    return get_http(url, body, {
        "Content-Type": "text/xml; charset=utf-8",
        "SOAPAction": f'"{action}"',
        **(headers or {}),
    })


class Contract:
    def __init__(self, document):
        self.root = parse(document)
        if self.root.tag != q(WSDL, "definitions") or self.root.get("targetNamespace") != FLEET:
            raise ValueError("Unexpected fleet WSDL namespace")
        binding = self.root.find(f"./{q(WSDL, 'binding')}[@name='FleetSoapBinding']")
        if binding is None:
            raise ValueError("Fleet SOAP binding is missing")
        operation = binding.find(f"./{q(WSDL, 'operation')}[@name='GetFleet']/{q(WSDL_SOAP, 'operation')}")
        self.address = self.root.find(
            f"./{q(WSDL, 'service')}[@name='FleetService']/{q(WSDL, 'port')}[@name='FleetSoapPort']/{q(WSDL_SOAP, 'address')}"
        )
        if operation is None or self.address is None or not operation.get("soapAction"):
            raise ValueError("Missing GetFleet SOAP action or service address")
        self.action = operation.get("soapAction")
        schema = self.root.find(f"./{q(WSDL, 'types')}/{q(XSD, 'schema')}")
        if schema is None or schema.xpath(".//xs:include | .//xs:import | .//xs:redefine", namespaces={"xs": XSD}):
            raise ValueError("Expected an embedded fleet schema")
        self.schema = etree.XMLSchema(parse(xml(schema)))
