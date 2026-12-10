package uav.integration;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.io.StringWriter;
import javax.xml.XMLConstants;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.stream.XMLOutputFactory;
import javax.xml.stream.XMLStreamWriter;
import org.apache.camel.Exchange;
import org.w3c.dom.Element;
import org.xml.sax.helpers.DefaultHandler;

final class SoapFleet {
    private static final String SOAP = "http://schemas.xmlsoap.org/soap/envelope/";
    private static final String FLEET = "urn:uav:integration";
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final int MAX_REQUEST_BYTES = 16_384;

    private SoapFleet() {}

    static void prepareRequest(Exchange exchange) throws Exception {
        var message = exchange.getMessage();
        var key = message.getHeader("x-api-key", String.class);
        Element request = readOperation(exchange);
        if (!named(request, FLEET, "GetFleet") || !request.getTextContent().isBlank()
                || request.getElementsByTagName("*").getLength() != 0) {
            throw new InvalidRequest();
        }
        message.getHeaders().clear();
        if (key != null) message.setHeader("x-api-key", key);
        message.setHeader(Exchange.HTTP_METHOD, "GET");
        message.setBody(null);
    }

    static Element readOperation(Exchange exchange) throws InvalidRequest {
        try (InputStream input = exchange.getMessage().getBody(InputStream.class)) {
            if (input == null) throw new InvalidRequest();
            byte[] data = input.readNBytes(MAX_REQUEST_BYTES + 1);
            if (data.length > MAX_REQUEST_BYTES) throw new InvalidRequest();
            var factory = DocumentBuilderFactory.newInstance();
            factory.setNamespaceAware(true);
            factory.setFeature(XMLConstants.FEATURE_SECURE_PROCESSING, true);
            factory.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
            factory.setAttribute(XMLConstants.ACCESS_EXTERNAL_DTD, "");
            factory.setAttribute(XMLConstants.ACCESS_EXTERNAL_SCHEMA, "");
            var parser = factory.newDocumentBuilder();
            parser.setErrorHandler(new DefaultHandler());
            var root = parser.parse(new ByteArrayInputStream(data)).getDocumentElement();
            Element body = onlyChild(root);
            Element request = body == null ? null : onlyChild(body);
            if (!named(root, SOAP, "Envelope") || !named(body, SOAP, "Body") || request == null) {
                throw new InvalidRequest();
            }
            return request;
        } catch (Exception error) {
            throw new InvalidRequest();
        }
    }

    static void writeResponse(Exchange exchange) throws Exception {
        var message = exchange.getMessage();
        int status = message.getHeader(Exchange.HTTP_RESPONSE_CODE, Integer.class);
        if (status == 401 || status == 403) {
            fault(exchange, status, "Client", "Fleet API rejected the API key");
            return;
        }
        if (status != 200) {
            fault(exchange, 502, "Server", "Fleet API unavailable");
            return;
        }
        JsonNode fleet = JSON.readTree(message.getBody(String.class));
        if (!fleet.isArray()) throw new IllegalStateException("Expected a fleet array");
        reply(exchange, 200, xml -> {
            xml.writeStartElement("uav", "GetFleetResponse", FLEET);
            xml.writeNamespace("uav", FLEET);
            for (JsonNode drone : fleet) {
                xml.writeStartElement("uav", "Drone", FLEET);
                for (var fields = drone.fields(); fields.hasNext();) {
                    var field = fields.next();
                    xml.writeStartElement("uav", "Field", FLEET);
                    xml.writeAttribute("name", field.getKey());
                    if (field.getValue().isNull()) {
                        xml.writeAttribute("null", "true");
                    } else {
                        xml.writeCharacters(field.getValue().asText());
                    }
                    xml.writeEndElement();
                }
                xml.writeEndElement();
            }
            xml.writeEndElement();
        });
    }

    static void fault(Exchange exchange, int status, String code, String detail) throws Exception {
        reply(exchange, status, xml -> {
            xml.writeStartElement("soap", "Fault", SOAP);
            element(xml, "faultcode", "soap:" + code);
            element(xml, "faultstring", detail);
            xml.writeEndElement();
        });
    }

    static void reply(Exchange exchange, int status, Payload payload) throws Exception {
        var output = new StringWriter();
        var xml = XMLOutputFactory.newFactory().createXMLStreamWriter(output);
        xml.writeStartDocument("UTF-8", "1.0");
        xml.writeStartElement("soap", "Envelope", SOAP);
        xml.writeNamespace("soap", SOAP);
        xml.writeStartElement("soap", "Body", SOAP);
        payload.write(xml);
        xml.writeEndDocument();
        xml.close();
        var message = exchange.getMessage();
        message.getHeaders().clear();
        message.setHeader(Exchange.HTTP_RESPONSE_CODE, status);
        message.setHeader(Exchange.CONTENT_TYPE, "text/xml; charset=UTF-8");
        message.setBody(output.toString());
    }

    private static void element(XMLStreamWriter xml, String name, String value) throws Exception {
        xml.writeStartElement(name);
        xml.writeCharacters(value);
        xml.writeEndElement();
    }

    static boolean named(Element element, String namespace, String name) {
        return element != null && namespace.equals(element.getNamespaceURI()) && name.equals(element.getLocalName());
    }

    private static Element onlyChild(Element parent) {
        Element found = null;
        for (var child = parent.getFirstChild(); child != null; child = child.getNextSibling()) {
            if (child instanceof Element element) {
                if (found != null) return null;
                found = element;
            } else if (!child.getTextContent().isBlank()) {
                return null;
            }
        }
        return found;
    }

    @FunctionalInterface
    interface Payload {
        void write(XMLStreamWriter xml) throws Exception;
    }

    static final class InvalidRequest extends Exception {}
}
