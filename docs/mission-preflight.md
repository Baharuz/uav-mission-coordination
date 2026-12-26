# ATLAS uçuş öncesi hava kontrolü

**Görevler → Planlandı → Uçuş öncesi hava kontrolü** bölümünde ilk rota
noktasının koordinatları, hedef irtifa, seçilen rüzgâr seviyesi, yağış,
gözlem zamanı ve her aracın pil yüzdesiyle birlikte Türkçe gerekçeler görünür.
Görevi başlatırken sunucu verileri yeniden değerlendirir.

## Veri ve karar akışı

1. API Gateway, oturum anahtarını doğrular. `GET /api/missions/:id/preflight`
   izleyici, operatör ve yöneticiye açıktır. Bu çağrı veri tabanına yazmaz.
2. Mission Service, PostgreSQL'den en küçük `sequence_no` değerine sahip
   waypoint'i ve göreve atanmış araçların modelini, seri numarasını ve
   güncel pilini okur. Rota yoksa Manisa (38.612, 27.426) ve 10 m kullanılır.
3. Weather Service, Open-Meteo'dan 10, 80 ve 120 m rüzgârlarını aynı istekte
   alır. En yakın seviye seçilir. Eşit uzaklıkta yüksek seviye kullanılır.
   Örneğin 100 m hedef için 120 m seçilir. 120 m üzerindeki hedefler için
   120 m model verisi gösterilir. Yağış ve hava kodu yüzey tahminidir.
4. Başarılı veriler süreç başına koordinat çiftiyle beş dakika saklanır.
   Aynı noktadaki eşzamanlı istekler tek sorguyu paylaşır. Pil ve atama
   kayıtları her kontrolde yeniden okunur. Beş dakikalık bekleme dolmadan
   **Yenile** düğmesi aynı hava ölçümünü kullanabilir.
5. [Karar modülü](../services/mission-service/domain/flight-envelope.js)
   her araç için bir karar ve gerekçe listesi üretir. En ağır karar görevin
   hava kararını belirler. Atanmamış görev için mevcut atama kuralı geçerlidir.

| Araç | Rüzgâr dikkat / engel (km/sa) | Yağış dikkat / engel (mm) |
|---|---:|---:|
| Quadcopter | >25 / >35 | >0,5 / >2 |
| Fixed Wing | >35 / >50 | >1 / >4 |

Eşikler kesin büyüktür. Rüzgâr dikkat aralığındayken %40 altında batarya
uçuşu engeller. Fırtına (95–99) ve kar (71–77) iki tip için de `no_go`,
sis (45–48) `caution` üretir. Tanınmayan modele Quadcopter sınırları
uygulanır ve gerekçeye dikkat uyarısı eklenir. Bu değerler ATLAS için
tanımlanan deney kurallarıdır.

Kar sağanağı (85 ve 86), donan çisenti (56 ve 57) ve donan yağmur
(66 ve 67) yağış miktarı sıfır olsa bile her iki araçta `no_go` üretir.
Donan yağış gerekçesinde pervane buzlanması açıkça belirtilir.

## Genel Bakış ve sistem durumu

`GET /api/weather` yanıtındaki `flightOutlook` dizisi Manisa'da 10, 80 ve
120 m rüzgâr hızlarıyla her seviyede Quadcopter ve Fixed Wing için genel
hava kararlarını içerir. Genel uygunlukta pil varsayımı yapılmaz. Görev
başlatırken atanan araçların pilleri kullanılır. Sistem durumu ekranı
[altı katmanlı mimarideki](architecture.md) Open-Meteo erişimini bağımsız
olarak yoklar. Önbellek süresi içindeki bir görev tahmini, harici API
yoklamasının çevrimdışı görünmesiyle aynı anda kullanılabilir.

## API ve uyarılar

```bash
curl -sS -H "x-api-key: $VIEWER_API_KEY" "$API/api/missions/$ID/preflight"
curl -i -X PATCH -H "x-api-key: $OPERATOR_API_KEY" -H 'Content-Type: application/json' \
  -d '{"status":"active"}' "$API/api/missions/$ID/status"
```

- `go` ve `caution` başlatmaya izin verir. Open-Meteo zaman aşımında veya
  eksik yanıtta `weatherStatus: "weather_unavailable"`, `weather: null` ve
  `decision: "caution"` döner. Hava servisi için zaman aşımı dört saniyedir.
- Tek bir `no_go` tüm görevi planlandı durumunda tutar. Reddedilen her araç
  için `alerts` tablosuna görev ve araç kimliğiyle `critical` kaydı yazılır.
  İşlem onaylandıktan sonra HTTP 409 ve `preflight` ayrıntıları döner.
- Yetkili kullanıcı ATLAS'taki **Hava engelini onayla ve başlat** eylemini
  onayladığında `{"status":"active","overrideWeather":true}` gönderilir.
  Mission Service, anahtarı Gateway'in `/api/session` uç noktasından doğrular.
  Rol doğrulanamazsa HTTP 403 döner. Görev başlarsa engel oluşturan her
  araç için `warning` kaydedilir. Mevcut araç uygunluğu ve görev durum
  geçiş kuralları her durumda uygulanır. Özel Gateway portu kullanılıyorsa
  Mission Service'in `API_GATEWAY_URL` ayarı ilgili adrese yönlendirilmelidir.

## Tekrarlanabilir sınama

```bash
(cd services/mission-service && npm test)
(cd services/api-gateway && npm run build && npm test)
(cd frontend && npm run build)
bash scripts/verify-preflight.sh
```

Son komut, PostgreSQL 16 araçları, Python 3 ve kurulu Node bağımlılıklarını
kullanır. Gerekirse `PG_BIN` ile PostgreSQL'in bin dizini belirtilebilir.
Geçici kümenin özel Unix soketi ile 36100 ve 36101 test portlarını kullanır.
Testte Open-Meteo yanıtı sabitlenir. Gerçek Gateway ve Mission Service üzerinden
120 m'de 42 km/sa rüzgârda Quadcopter için `no_go`, Fixed Wing için `caution`,
409 sonrasında `critical` kaydının kalıcılığı, rol kontrolü, çevrimdışı
başlatma ve yetkili geçişin `warning` kaydı denetlenir.
