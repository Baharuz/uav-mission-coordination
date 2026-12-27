# ATLAS altı katmanlı mimari

```mermaid
flowchart TB
    Atlas["1 · Sunum: Vue ATLAS"]
    Gateway["2 · API: Node.js Gateway"]
    Camel["3 · Entegrasyon: Apache Camel"]
    Soap["SOAP istemcisi · WSDL / UDDI"]
    Rabbit["RabbitMQ · uav.telemetry"]
    Failed["RabbitMQ · uav.telemetry.invalid"]
    Mission["4 · Uygulama: Mission Service"]
    Telemetry["4 · Uygulama: Telemetry Service"]
    Weather["4 · Uygulama: Weather Service"]
    Meteo["Harici API · Open-Meteo"]
    Envelope["5 · Etki alanı: uçuş zarfı · flight-envelope.js"]
    Domain["5 · Etki alanı: görev doğrulama ve durum geçişleri"]
    MissionRepo["6 · MissionRepository / DashboardRepository"]
    TelemetryRepo["6 · TelemetryRepository"]
    Database[("6 · PostgreSQL: görev, durum geçmişi ve telemetri")]
    Atlas -->|HTTP JSON| Gateway
    Soap <-->|SOAP 1.1 ve servis keşfi| Camel
    Camel -->|Filo REST sorgusu| Gateway
    Rabbit --> Camel
    Camel -->|HTTP telemetri alımı| Telemetry
    Rabbit -->|Reddedilen ileti| Failed
    Gateway -->|Yerel HTTP| Mission
    Gateway -->|gRPC GetDrones| Telemetry
    Mission -->|Görev noktası ve Manisa sorgusu| Weather
    Weather <-->|HTTPS / JSON| Meteo
    Gateway -.->|Harici API yoklaması| Weather
    Mission -->|Hava, İHA tipi ve pil| Envelope
    Mission --> Domain
    Mission --> MissionRepo
    Telemetry --> TelemetryRepo
    MissionRepo --> Database
    TelemetryRepo --> Database
```

ATLAS mevcut filo, görev ve uyarı REST sözleşmelerini kullanır. Gateway API
anahtarlarını ve HTTP girdisini denetler, isteği ilgili servise iletir ve
durum kodu ile JSON yanıtını döndürür. SQL, PostgreSQL istemcisi ve prosedür
çağrıları repository katmanındadır. Mission Service ayrıca panelin filo,
uyarı ve maskeli kullanıcı okuma modellerini sunar. Gateway dışındaki
HTTP alım uçları yerel ve güvenilen geliştirme ortamı için loopback'e bağlıdır.

## Hava servisi ve uçuş zarfı

Weather Service, Open-Meteo sorgularını, yanıt doğrulamasını ve koordinata
göre beş dakikalık önbelleği yönetir. Mission Service aynı sağlayıcıyı
ve [uçuş zarfı kurallarını](../services/mission-service/domain/flight-envelope.js)
Genel Bakış ve görev kontrolü için kullanır. Genel Bakış'ta Manisa için
10, 80 ve 120 m rüzgârlarının iki modele etkisi gösterilir. Görevde ilk
rota noktası, hedef irtifaya en yakın seviye ve atanmış İHA'ların güncel
pilleri kullanılır. Rota yoksa Manisa'daki 10 m seviyesi kullanılır.

Sistem Durumu, altı yerel bileşen ve **Harici API · Open-Meteo** için
yedi yoklama gösterir. Dördüncü akış **Görev → Open-Meteo → Pre-Flight**
adını taşır. Gateway, Manisa için 1,5 saniye bütçeyle doğrudan sağlayıcı
yanıtını doğrular. Bu yoklama beş dakikalık hava önbelleğini atlar.
Bağlantı kesilirse sağlayıcı çevrimdışı, yerel bileşenler çalışıyorsa
akış kısmi görünür. Bir görevin uçuş kararı için kendi kontrolü kullanılır.

## Görev yaşam döngüsü

| HTTP yolu | Yetki | Başarılı yanıt |
| --- | --- | --- |
| `GET /api/weather` | Viewer, Operator, Admin | 200, varsayılan Manisa veya `?lat=&lon=` koordinatı için hava verisi ve üç seviyede modele göre genel uygunluk. Hava kaynağına erişilemezse 503 |
| `GET /api/missions/:id/preflight` | Viewer, Operator, Admin | 200, her araç için karar ve Türkçe gerekçeler. Salt okunur kontrol |
| `GET /api/drones` / `GET /api/drones/:id` | Viewer, Operator, Admin | 200, Telemetry Service üzerinden gRPC `GetDrones` ve `GetDroneById` yanıtları |
| `GET /api/missions` | Viewer, Operator, Admin | 200, en yeni 100 görev |
| `POST /api/missions` | Operator, Admin | 201, oluşturulan görev |
| `POST /api/missions/:id/assign` | Operator, Admin | 204 |
| `PATCH /api/missions/:id/status` | Operator, Admin | 200, güncellenen görev. Başlatmada hava engeli varsa 409, görev planlı kalır ve kritik uyarı kaydedilir |
| `POST /api/missions/:id/complete` | Operator, Admin | 204 |
| `POST /api/missions/:id/cancel` | Operator, Admin | 204 |
| `GET /api/missions/:id/history` | Viewer, Operator, Admin | 200, kronolojik durum geçmişi |

Oluşturma gövdesi `{"name":"Örnek görev","createdBy":2}`, atama gövdesi
`{"droneId":2,"operatorId":2}`, durum gövdesi ise
`{"status":"active"}` biçimindedir. Kimlikler pozitif tam sayıdır ve görev
adı kırpıldıktan sonra 1–200 karakter olmalıdır. `createdBy` mevcut bir
kullanıcıyı, `operatorId` ise PostgreSQL'de operator rolü bulunan bir
kullanıcıyı göstermelidir. Paylaşılan API anahtarı oturum sahibini temsil
etmediğinden bu kimlikler istek gövdesinden alınır.

`planned → active` geçişinde Mission Service hava verisini kilitlerden önce alır.
İşlem içinde rota noktasını, atamaları ve pil değerlerini tekrar kontrol eder.
Tek bir `no_go` kararı ilgili araç için `critical` uyarısı oluşturur. Uyarı
kaydı kesinleşince HTTP 409 döner. `overrideWeather: true` ile yetkili
operator veya admin açık onay verirse Gateway rolü `/api/session` ile
doğrulanır, ilgili araca `warning` yazılır ve görev başlatılır.
Hava verisi alınamazsa `weather_unavailable` ve `caution` ile mevcut görev
kuralları uygulanır. [Karar sınırları ve örnek istekler](mission-preflight.md).

Görev `planned` olarak açılır. İzin verilen geçişler
`planned → active`, `planned → cancelled`, `active → completed` ve
`active → cancelled` şeklindedir. Tamamlanan ve iptal edilen görevler
son durumdadır. Atama yalnızca planlanan göreve yapılır. Başlatmada en az
bir atanmış ve müsait İHA gerekir. İHA satırları kimlik sırasıyla kilitlenir
ve müsaitlik kilitler alındıktan sonra tekrar denetlenir. Bu nedenle aynı
İHA'yı paylaşan iki planlanan görevden yalnızca biri aktif olabilir.

`assign_drone` ve `complete_mission` çağrıları repository üzerinden geçer.
Tamamlama veya aktif görevi iptal etme, atanmış İHA'ları serbest bırakır.
`completed_at` başlamış görevin kapanış zamanıdır. Başlamadan iptal edilen
görevde bu alan boş kalır. PostgreSQL tetikleyicisi oluşturma ve geçişleri
aynı transaction'da `mission_status_history` tablosuna yazar.
`mission_status_history_after_insert` başlangıç kaydını oluşturur.
`mission_status_history_after_update` yalnızca eski ve yeni durum farklıysa
çalışır. Ad değişikliği veya aynı durumun yeniden yazılması kayıt üretmez.
Migration öncesindeki görevler için o andaki durum başlangıç kaydı olarak tutulur.

## Telemetri ve servis keşfi

Camel, `{"id":2,"battery":73,"altitude":123}` biçimindeki RabbitMQ demo
iletisini Telemetry Service'e yollar. Servis `DATABASE_URL` gerektirir. Ölçüm `telemetry`
tablosuna eklenir, varsa aktif görevle ilişkilendirilir ve filonun pil bilgisi
aynı transaction'da güncellenir. İleti konum taşımadığında koordinatlar boş
kalır. Geçersiz ölçümler ve iletim hataları broker'ın hata kuyruğuna gider.
Başarılı kaydın ardından bağlantı kesilirse broker aynı ölçümü tekrar
teslim edebilir. Camel demo ileti sözleşmesi bu davranışı korur. UUID ile
tekilleştirilen ayrı işçi [telemetri kuyruğu örneğinde](../services/telemetry-queue/README.md) bulunur.

gRPC `GetDrones` ve REST `/api/fleet`, `v_fleet_status` ile
`v_latest_telemetry` görünümlerini kullanır. SOAP `GetFleet` aynı REST
yanıtını XML olarak sunar. gRPC'nin mevcut `int32 altitude` alanı irtifayı
en yakın tam metreye yuvarlar ve ölçüm bulunmadığında `0` döndürür.
REST ve SOAP ondalıklı değerleri ve boş ölçümleri korur.

Entegrasyon servisi, WSDL 1.1 sözleşmesini `GET /soap/fleet.wsdl` adresinde
ve Fleet SOAP işlemini `POST /soap/fleet` adresinde sunar.
`POST /uddi/inquiry` uç noktası `get_serviceDetail` üzerinden
`uddi:uav.example.test:fleet` kaydını ve WSDL adresini döndürür. Demo,
tek kayıt için salt okunur UDDI v3 sorgusu sağlar.
[WSDL 1.1](https://www.w3.org/TR/wsdl.html) · [OASIS UDDI v3](https://www.oasis-open.org/committees/uddi-spec/doc/spec/v3/uddi_v3.htm)

## Uçtan uca doğrulama

[Ana README](../README.md) sırasıyla ayrı bir örnek veritabanına
`001_schema.sql`, `002_logic.sql`, `003_seed.sql`, `004_permissions.sql` ve
`007_mission_status_history.sql`, `008_px4_telemetry.sql` ve `009_telemetry_event_id.sql` dosyalarından sonra 011, 013 ve 015 dosyalarını uygulayın. [Şema seçenekleri](../database/README.md#select-the-schema-before-starting-the-services) bölümünde tüm sıra yer alır. Mission Service ve
Telemetry Service'i bu veritabanına bağlayın. Gateway, RabbitMQ Management
eklentisi ve [Camel](../services/integration-service/README.md) çalışıyor
olmalıdır. Test bir örnek görev akışı oluşturur, telemetri kaydı ekler ve
hata kuyruğuna örnek ileti bırakır. Örnek veri ve boş hata kuyruğu bulunan
ayrı bir demo ortamında çalıştırın.

Yerel Gateway `.env` dosyasındaki üç anahtarı test sürecine aktarın.
Varsayılan adresler Gateway için `127.0.0.1:3000`, Camel için
`127.0.0.1:8081`, RabbitMQ Management için `127.0.0.1:15672`.

```sh
set -a
. services/api-gateway/.env
set +a
python3 scripts/verify-architecture.py
mvn -f services/integration-service/pom.xml verify
psql -v ON_ERROR_STOP=1 -d uav_missions -v profile=atlas -f database/006_design_checks.sql
```

Alternatif adresleri `GATEWAY_URL`, `CAMEL_URL`, `RABBITMQ_MANAGEMENT_URL`
ile belirleyin. Test varsayılan olarak broker'ın yerel `guest` hesabını ve
`/` vhost'unu kullanır. Diğer ortamlar için `RABBITMQ_USER`,
`RABBITMQ_PASSWORD` ve `RABBITMQ_VHOST` ayarlanabilir.

Yerel doğrulamada alınan çıktı:

```text
Mission lifecycle, permissions, concurrent activation and trigger history: OK
WSDL, UDDI service lookup, SOAP/REST response and SOAP fault: OK
RabbitMQ → PostgreSQL → ATLAS / gRPC and invalid queue: OK (mission=4, drone=2)
Active cancellation, history and drone release: OK
```

Aynı çalıştırmada servis veritabanından doğrulanan satır:

```sql
SELECT drone_id, mission_id, altitude_m, battery_percent
FROM telemetry WHERE altitude_m = 123 ORDER BY id DESC LIMIT 1;
```

```text
 drone_id | mission_id | altitude_m | battery_percent
----------+------------+------------+-----------------
        2 |          4 |     123.00 |              73
```

Telemetri servisi yeniden başlatıldıktan sonra aynı ölçüm gRPC üzerinden
tekrar okundu:

```text
Telemetry Service restart: drone=2 battery=73 altitude=123 status=idle
```

### REST, SOAP ve gRPC filo tutarlılığı

`scripts/verify-architecture.py`, RabbitMQ ölçümünden önce ve sonra bütün
filoyu karşılaştırır. SOAP alanlarının tamamı REST ile eşleştirilir. gRPC
için İHA kimliği, ad, durum, pil ve gRPC sözleşmesine göre dönüştürülmüş
irtifa karşılaştırılır.

Ayrı doğrulama veritabanına yalnızca PostgreSQL üzerinden dördüncü bir İHA
ve `145.50 m` ölçümü eklendi. İHA üç yanıtta da göründü ve ayrıca doğrudan
gRPC istemcisiyle okundu. Test sonunda ek İHA ve ölçüm kaldırıldı.

```text
REST /api/fleet, SOAP GetFleet, gRPC GetDrones: 4 drones match before and after telemetry
Direct gRPC GetDrones: 4 drones; added PostgreSQL drone battery=47, altitude=146, status=maintenance
```

`DATABASE_URL` olmadan başlatma kontrolünün çıktısı:

```text
Error: Telemetry Service requires DATABASE_URL
```
