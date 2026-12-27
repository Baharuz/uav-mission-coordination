package uav.integration;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import org.apache.camel.Exchange;

final class FleetDiscovery {
    private static final String UDDI = "urn:uddi-org:api_v3";
    private static final String SERVICE_KEY = "uddi:uav.example.test:fleet";
    private final String wsdl;
    private final String wsdlUrl;

    FleetDiscovery(String baseUrl) throws Exception {
        wsdlUrl = baseUrl + "/soap/fleet.wsdl";
        try (InputStream input = FleetDiscovery.class.getResourceAsStream("/fleet.wsdl")) {
            if (input == null) throw new IllegalStateException("Fleet WSDL missing");
            wsdl = new String(input.readAllBytes(), StandardCharsets.UTF_8)
                .replace("@FLEET_URL@", baseUrl + "/soap/fleet");
        }
    }

    void contract(Exchange exchange) {
        exchange.getMessage().setHeader(Exchange.CONTENT_TYPE, "text/xml; charset=UTF-8");
        exchange.getMessage().setBody(wsdl);
    }

    void lookup(Exchange exchange) throws Exception {
        var operation = SoapFleet.readOperation(exchange);
        var keys = operation.getElementsByTagNameNS(UDDI, "serviceKey");
        if (!SoapFleet.named(operation, UDDI, "get_serviceDetail") || keys.getLength() != 1
                || keys.item(0).getParentNode() != operation) {
            throw new SoapFleet.InvalidRequest();
        }
        if (!SERVICE_KEY.equals(keys.item(0).getTextContent().trim())) {
            SoapFleet.fault(exchange, 404, "Client", "Unknown UDDI service key");
            return;
        }

        SoapFleet.reply(exchange, 200, xml -> {
            xml.writeStartElement("", "serviceDetail", UDDI);
            xml.writeDefaultNamespace(UDDI);
            xml.writeStartElement("", "businessService", UDDI);
            xml.writeAttribute("businessKey", "uddi:uav.example.test:atlas");
            xml.writeAttribute("serviceKey", SERVICE_KEY);
            xml.writeStartElement("", "name", UDDI);
            xml.writeCharacters("ATLAS Fleet");
            xml.writeEndElement();
            xml.writeStartElement("", "bindingTemplates", UDDI);
            xml.writeStartElement("", "bindingTemplate", UDDI);
            xml.writeAttribute("bindingKey", "uddi:uav.example.test:fleet-soap");
            xml.writeAttribute("serviceKey", SERVICE_KEY);
            xml.writeStartElement("", "accessPoint", UDDI);
            xml.writeAttribute("useType", "wsdlDeployment");
            xml.writeCharacters(wsdlUrl);
            xml.writeEndElement();
            xml.writeEndElement();
            xml.writeEndElement();
            xml.writeEndElement();
            xml.writeEndElement();
        });
    }
}
