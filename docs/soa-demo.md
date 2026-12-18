# SOA canlı demo

Önce README'deki PostgreSQL, API ve Vue kurulumunu tamamlayın. `uav_app` izinleri için `database/004_permissions.sql` uygulanmış olmalı. Demo boyunca operatör API anahtarı kullanın.

## 1. Altı katman

`docs/soa-architecture.md` dosyasındaki Mermaid diyagramını açın. ATLAS → API geçidi → iş akışı → servisler → veri ve dış entegrasyon yollarını anlatın.

## 2. SOAP / WSDL / XML

Tarayıcıda `http://localhost:3000/soap/mission?wsdl` açın. WSDL'de `CreateMission` işlemini ve `MissionPort` adresini gösterin. PowerShell'de:

```powershell
$headers = @{ "x-api-key" = "<OPERATOR_API_KEY>"; SOAPAction = "urn:uav:mission/CreateMission" }
$body = '<?xml version="1.0" encoding="UTF-8"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body><CreateMissionRequest xmlns="urn:uav:mission"><name>SOAP Demo Gorevi</name><createdBy>2</createdBy></CreateMissionRequest></soap:Body></soap:Envelope>'
Invoke-WebRequest -Uri "http://localhost:3000/soap/mission" -Method Post -Headers $headers -ContentType "text/xml; charset=utf-8" -Body $body
```

`createdBy` değerini veritabanındaki gerçek operatör veya yönetici kullanıcı kimliğiyle değiştirin. XML yanıtında `id`, `name` ve `status` alanlarını gösterin. SOAP ve REST aynı görev oluşturma mantığını kullanır.

## 3. gRPC

`services/telemetry-service/telemetry.proto` dosyasındaki `GetDrones`, `Drone` ve `DroneList` tanımlarını açın. Üçüncü terminalde `node services/telemetry-service/server.js` çalıştırın. Ardından:

```powershell
Invoke-RestMethod -Uri "http://localhost:3000/api/drones" -Headers @{ "x-api-key" = "<VIEWER_API_KEY>" }
```

API geçidi proto sözleşmesiyle `127.0.0.1:50051` üzerindeki servisi çağırır. Servisi kapatıp aynı isteği gönderirseniz geçit `503` döner.

## 4. ATLAS üzerinden görev oluşturma

`http://localhost:5173` üzerinde operatör veya yönetici anahtarıyla oturum açın. **Yeni görev** alanına ad ve `users` tablosundaki operatör/yönetici kimliğini girin. **Görev oluştur** düğmesine basın. Yeni görev listede `Planlandı` durumuyla görünür. İzleyici anahtarının yazma yetkisi yoktur.

## 5. Hazır API / Open-Meteo

Panelde **Hava durumu · Ankara** kartını gösterin. Kaynağı doğrudan görmek için:

```powershell
Invoke-RestMethod -Uri "http://localhost:3000/api/weather?latitude=39.93&longitude=32.86" -Headers @{ "x-api-key" = "<VIEWER_API_KEY>" }
```

Yanıtta `source: Open-Meteo`, `current` ve `current_units` alanlarını gösterin. Bu adım internet bağlantısı gerektirir.
