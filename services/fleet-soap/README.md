# Filo SOAP ve UDDI demosu

Mevcut `GET /api/fleet` PostgreSQL’den filo ve son telemetriyi okur.
`GetDrones(Empty) → DroneList` güncel dalda aynı PostgreSQL filosunu okur.
Bu bağımsız Python SOAP servisi `/api/fleet` verisini kullanır. Camel ESB
varsayılan 8081 portunda, Python Fleet SOAP 8082 portunda çalışır.
İki servisin WSDL ve XML sözleşmeleri farklıdır; kendi istemcilerini kullanın.

## SOAP servisi

PostgreSQL ve API Gateway’i başlatın. Bu klasörden Python 3 ile çalıştırın:

```bash
python -m pip install -r requirements.txt
python server.py
```

Varsayılan kaynak `http://127.0.0.1:3000/api/fleet` adresidir.
`FLEET_API_URL` ile değiştirilebilir. WSDL varsayılan olarak
`http://127.0.0.1:8082/soap/fleet?wsdl` adresinden sunulur. Hizmetin
dinleme portu `FLEET_SOAP_PORT` (varsayılan 8082; eski `SOAP_PORT` için geriye uyumlu), WSDL'de ilan edilen adres
`FLEET_SOAP_ADDRESS` ile ayarlanır.

WSDL 1.1, SOAP 1.1 document/literal binding ve `GetFleet` işlemini tanımlar.
İstek boştur. Yanıt birden çok İHA içerebilir. Henüz alınmamış telemetri
alanları XML’de yer almaz. SOAP istemcisi API izleyici anahtarını HTTP
`x-api-key` başlığında iletir. Servis bu anahtarı Gateway'e aktarır.

İzleyici anahtarını `FLEET_API_KEY` ortam değişkenine ayarlayın:

```bash
python client.py call --output evidence/direct
python client.py call --invalid --output evidence/direct
```

İkinci çağrı, şema dışı bir öğe gönderir. Beklenen cevap HTTP 500,
`soap:Client` ve `InvalidRequest` ayrıntısıdır.

## UDDI v3 yayınlama ve keşif

[Apache jUDDI](https://juddi.apache.org/) gibi bir UDDI v3 kayıtçısının
SOAP 1.1 Security, Publish ve Inquiry uç noktaları gerekir. Yerel demo için
hazır Tomcat dağıtımı kullanılabilir. Yayıncı kimliğini `UDDI_USER` ve
`UDDI_PASSWORD` ortam değişkenlerinde verin. Keşif için yalnızca Inquiry
erişimi ve filo API anahtarı gerekir.

PowerShell’de değişkenler `$env:UDDI_USER` biçiminde ayarlanabilir.
Aşağıdaki uç noktalar 8380 portunda çalışan yerel jUDDI örneğidir.

```bash
REG=http://127.0.0.1:8380/juddiv3/services
python client.py publish --security "$REG/security" --publish "$REG/publish" --output evidence/published
python client.py discover --inquiry "$REG/inquiry" --output evidence/discovered
```

Yayıncı `get_authToken`, `save_business`, `save_tModel` ve `save_service`
çağrılarını kullanır. `businessService` içinde bir `bindingTemplate` vardır.
Binding’in `accessPoint` alanı SOAP adresini, tModel’in
`overviewURL` alanı ise WSDL adresini tutar. Her yayın çalıştırması yeni
bir kayıt oluşturur. Tekrar denemede yeni bir `--service-name` seçin veya
önceki demo kaydını kayıtçı yönetimi üzerinden kaldırın.

Keşif istemcisi `find_service`, `get_serviceDetail` ve `get_tModelDetail`
ile kayıtları okur. Servis adı ve anahtarları eşleşmeli, adres WSDL’deki
`soap:address` ile aynı olmalı ve iki URL de `--fleet-origin` ile izin
verilen kökene ait olmalıdır. Sonra istemci SOAPAction’ı WSDL’den alır,
çağrıyı yapar ve yanıtı gömülü XSD ile doğrular. Yayın kimlik bilgileri
ve Filo API anahtarı XML doğrulama dosyalarına yazılmaz.

The [external jUDDI verification log](../../docs/validation/juddi-external.txt) records publication, discovery and the resulting SOAP call against ATLAS.
