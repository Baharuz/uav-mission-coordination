# Altı katmanlı SOA mimarisi

```mermaid
flowchart TB
  UI["1. Sunum: ATLAS Vue paneli"] --> GW["2. API geçidi: Node.js/Express, rol denetimi"]
  GW --> ORCH["3. İş akışı: görev oluşturma ve doğrulama"]
  ORCH --> SERVICES["4. Servisler: SOAP görev sözleşmesi, gRPC telemetri"]
  SERVICES --> DATA["5. Veri: PostgreSQL görev, filo ve uyarı tabloları"]
  SERVICES --> EXT["6. Dış entegrasyon: Open-Meteo"]
  GW --> SERVICES
```

1. **Sunum:** ATLAS, görev oluşturma formunu, görev listesini, filoyu ve hava durumunu gösterir.
2. **API geçidi:** REST uç noktalarını sunar; API anahtarıyla rolü doğrular.
3. **İş akışı:** Görev adını ve kullanıcı kimliğini doğrular, görev kaydını açar.
4. **Servisler:** SOAP sözleşmesi WSDL ile yayımlanır. Telemetri servisi `telemetry.proto` üzerinden gRPC yanıtı verir.
5. **Veri:** PostgreSQL görevleri, İHA'ları ve uyarıları saklar. Telemetri örneği ayrı ve bellektedir.
6. **Dış entegrasyon:** `/api/weather` Open-Meteo tahminini sunucu üzerinden alır.

## İletişim yolları

- Görev: ATLAS → `POST /api/missions` → PostgreSQL. Aynı oluşturma işlemi SOAP `CreateMission` ile de gösterilebilir.
- Telemetri: istemci → `GET /api/drones` → gRPC `GetDrones` → telemetri servisi.
- Hava durumu: ATLAS → `GET /api/weather?latitude=39.93&longitude=32.86` → Open-Meteo.

Bu katmanlar mantıksal sorumlulukları gösterir; ayrı süreç sayısı altı değildir.
