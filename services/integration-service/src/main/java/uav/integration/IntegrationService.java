package uav.integration;

import java.util.concurrent.CountDownLatch;
import org.apache.camel.Exchange;
import org.apache.camel.LoggingLevel;
import org.apache.camel.builder.RouteBuilder;
import org.apache.camel.impl.DefaultCamelContext;
import org.springframework.amqp.rabbit.connection.CachingConnectionFactory;

public final class IntegrationService {
    private IntegrationService() {}

    public static void main(String[] args) throws Exception {
        var context = new DefaultCamelContext();
        boolean rabbitEnabled = Boolean.parseBoolean(setting("RABBITMQ_ENABLED", "true"));
        var rabbit = new CachingConnectionFactory(
            setting("RABBITMQ_HOST", "127.0.0.1"), Integer.parseInt(setting("RABBITMQ_PORT", "5672")));
        rabbit.setUsername(setting("RABBITMQ_USER", "guest"));
        rabbit.setPassword(setting("RABBITMQ_PASSWORD", "guest"));
        rabbit.setVirtualHost(setting("RABBITMQ_VHOST", "/"));
        context.getRegistry().bind("rabbitConnection", rabbit);

        var stopped = new CountDownLatch(1);
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            context.stop();
            rabbit.destroy();
            stopped.countDown();
        }));

        int soapPort = Integer.parseInt(setting("SOAP_PORT", "8081"));
        String soapBase = "http://127.0.0.1:" + soapPort;
        var discovery = new FleetDiscovery(soapBase);
        context.addRoutes(new RouteBuilder() {
            @Override
            public void configure() {
                String gateway = setting("API_GATEWAY_URL", "http://127.0.0.1:3000");
                String telemetry = setting("TELEMETRY_URL", "http://127.0.0.1:50052");
                String httpOptions = "?bridgeEndpoint=true&connectTimeout=3000&responseTimeout=5000";

                from("jetty:" + soapBase + "/soap/fleet.wsdl?httpMethodRestrict=GET")
                    .routeId("fleet-wsdl")
                    .process(discovery::contract);

                from("jetty:" + soapBase + "/uddi/inquiry?httpMethodRestrict=POST")
                    .routeId("uddi-fleet-inquiry")
                    .onException(SoapFleet.InvalidRequest.class)
                        .handled(true)
                        .process(exchange -> SoapFleet.fault(exchange, 400, "Client", "Invalid UDDI inquiry"))
                    .end()
                    .process(discovery::lookup);

                from("jetty:" + soapBase + "/soap/fleet?httpMethodRestrict=POST")
                    .routeId("soap-fleet")
                    .onException(SoapFleet.InvalidRequest.class)
                        .handled(true)
                        .log(LoggingLevel.WARN, "SOAP fleet request rejected")
                        .process(exchange -> SoapFleet.fault(exchange, 400, "Client", "Invalid GetFleet request"))
                    .end()
                    .onException(Exception.class)
                        .handled(true)
                        .log(LoggingLevel.WARN, "SOAP fleet request failed at the gateway")
                        .process(exchange -> SoapFleet.fault(exchange, 502, "Server", "Fleet API unavailable"))
                    .end()
                    .process(SoapFleet::prepareRequest)
                    .to(gateway + "/api/fleet" + httpOptions + "&throwExceptionOnFailure=false")
                    .process(SoapFleet::writeResponse)
                    .log("SOAP fleet completed with HTTP ${header.CamelHttpResponseCode}");

                if (rabbitEnabled) {
                    from("spring-rabbitmq:uav.telemetry?connectionFactory=#rabbitConnection"
                            + "&queues=uav.telemetry.ingest&routingKey=telemetry.reading&autoDeclare=true"
                            + "&deadLetterExchange=uav.telemetry.dlx&deadLetterQueue=uav.telemetry.invalid"
                            + "&deadLetterRoutingKey=telemetry.rejected&rejectAndDontRequeue=true"
                            + "&maximumRetryAttempts=1")
                        .routeId("rabbitmq-telemetry")
                        .onException(Exception.class)
                            .handled(false)
                            .log(LoggingLevel.WARN, "Telemetry forwarding failed; RabbitMQ will dead-letter the message")
                        .end()
                        .removeHeaders("*")
                        .setHeader(Exchange.HTTP_METHOD, constant("POST"))
                        .setHeader(Exchange.CONTENT_TYPE, constant("application/json"))
                        .to(telemetry + "/telemetry" + httpOptions)
                        .log("Telemetry accepted by the telemetry service");
                }
            }
        });
        context.start();
        stopped.await();
    }

    private static String setting(String name, String fallback) {
        return System.getenv().getOrDefault(name, fallback);
    }
}
