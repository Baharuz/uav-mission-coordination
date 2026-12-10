# Apache Camel entegrasyon servisi

Camel, SOAP 1.1 filo sorgularını API Gateway'in `GET /api/fleet` çağrısına
dönüştürür. PostgreSQL'den gelen JSON, bir SOAP zarfında XML olarak döner.
SOAP istemcisi panelde kullanılan `x-api-key` başlığını gönderir.
Camel, gateway'in anahtar ve rol denetimlerini kullanır.

RabbitMQ'daki demo telemetri okumaları, mevcut telemetri servisinin
yerel HTTP alım noktasına iletilir. Başarılı okumalar aynı servisin gRPC
`GetDrones` yanıtında ve gateway'in `GET /api/drones` yanıtında görünür.
Telemetri servisi için `DATABASE_URL` zorunludur. Ölçüm PostgreSQL
`telemetry` tablosuna yazılır ve filonun pil değeri aynı transaction içinde
güncellenir. `GET /api/fleet`, SOAP filo sorgusu ve gRPC `GetDrones` aynı
güncel filo verisini kullanır.

## Çalıştırma

Java 21, Maven ve RabbitMQ gerekir. API Gateway'i PostgreSQL ile birlikte [ana
README'deki](../../README.md) gibi başlatın. Ayrı bir terminalde telemetri
servisini çalıştırın:

```sh
cd services/telemetry-service
npm ci
# .env.example dosyasını .env olarak kopyalayın ve DATABASE_URL değerini ayarlayın.
npm start
```

Depo kökünden Camel'i çalıştırın:

```sh
cd services/integration-service
mvn compile exec:java
```

| Ortam değişkeni | Varsayılan değer |
| --- | --- |
| `SOAP_PORT` | `8081` |
| `API_GATEWAY_URL` | `http://127.0.0.1:3000` |
| `TELEMETRY_URL` | `http://127.0.0.1:50052` |
| `RABBITMQ_ENABLED` | `true` |
| `RABBITMQ_HOST` | `127.0.0.1` |
| `RABBITMQ_PORT` | `5672` |
| `RABBITMQ_VHOST` | `/` |
| `RABBITMQ_USER` | `guest` |
| `RABBITMQ_PASSWORD` | `guest` |

Yalnızca SOAP akışını denemek için `RABBITMQ_ENABLED=false` kullanın.
SOAP ve telemetri HTTP dinleyicileri loopback arayüzüne bağlanır.
Telemetri portu değişirse telemetri servisinde `TELEMETRY_INGEST_PORT`,
Camel tarafında `TELEMETRY_URL` değerini güncelleyin.

## SOAP denemesi

`VIEWER_API_KEY` ortam değişkenini yerel gateway'in izleyici anahtarıyla
ayarlayın:

```sh
curl -sS http://127.0.0.1:8081/soap/fleet \
  -H "x-api-key: $VIEWER_API_KEY" \
  -H 'Content-Type: text/xml; charset=UTF-8' \
  --data-binary @- <<'XML'
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"
               xmlns:uav="urn:uav:integration">
  <soap:Body><uav:GetFleet/></soap:Body>
</soap:Envelope>
XML
```

Örnek veriyle `GetFleetResponse` üç `Drone` öğesi içerir. Her `Field`
öğesinin `name` özniteliği JSON alanının adıdır. Boş değerler `null="true"`
olarak işaretlenir. Geçersiz XML için HTTP 400, reddedilen anahtar için HTTP
401/403 ve gateway hatası için HTTP 502 ile birlikte SOAP Fault döner.

## RabbitMQ denemesi

Camel; `uav.telemetry` exchange'ini, `uav.telemetry.ingest` kuyruğunu ve
`telemetry.reading` routing key bağlantısını oluşturur. RabbitMQ Management
arayüzünde bu exchange'e aşağıdaki mesajı yayınlayın:

```json
{"id":1,"battery":73,"altitude":120}
```

`GET /api/drones` çağrısında ID 1'in pil değeri 73 olur. Geçersiz örnek
olarak aynı mesajı `"battery":101` ile yayınlayın. Telemetri servisi okumayı
reddeder ve RabbitMQ özgün mesajı `uav.telemetry.dlx` üzerinden
`uav.telemetry.invalid` kuyruğuna taşır. Telemetriye ulaşamayan mesajlar da
bu kuyrukta incelenebilir. Camel işlem sonucunu günlüğe yazar. API anahtarları
ve mesaj gövdeleri işlem günlüğüne eklenmez.

## WSDL ve UDDI sorgusu

Fleet SOAP sözleşmesi `GET /soap/fleet.wsdl` adresinde yayımlanır. Yerel
`POST /uddi/inquiry` uç noktası UDDI v3 SOAP `get_serviceDetail` işlemiyle
`uddi:uav.example.test:fleet` anahtarının WSDL adresini döndürür. Kayıt
salt okunurdur ve yalnızca ATLAS Fleet hizmetini içerir. Örnek komutlar için
[mimari ve doğrulama kılavuzuna](../../docs/architecture.md) bakın.

The separate Python Fleet SOAP service uses port 8082 by default (`FLEET_SOAP_PORT`); Camel retains 8081. See [its own contract and client](../fleet-soap/README.md).
