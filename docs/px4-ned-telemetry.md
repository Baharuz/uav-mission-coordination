# ATLAS canlı NED telemetrisi

PX4 okuyucusu MAVSDK `PositionVelocityNed` ve yerel konum sağlık bilgisini
okur. PostgreSQL `telemetry` ölçüm geçmişini, `v_fleet_status` ise her
aracın son NED ölçümünü sunar. Başka bir kaynak daha yeni bir batarya
ölçümü yazdığında da son NED ölçümü görülebilir. API Gateway, Mission
Service üzerinden `/api/fleet` yanıtını iletir. ATLAS Filo sayfası bu
yanıtı iki saniyede bir yeniler.

| Alan | Anlamı |
| --- | --- |
| `north_m`, `east_m`, `down_m` | PX4 yerel NED koordinatları, metre |
| `coordinate_frame`, `frame_id` | `LOCAL_NED` ve seri numarasına ve okuyucu oturumuna özgü çerçeve |
| `measurement_timestamp` | Okuyucunun MAVSDK NED örneğini aldığı UTC zaman. MAVSDK bu akışta PX4 ölçüm saati sunmaz. |
| `position_valid` | Ölçüm sırasında EKF yerel konum sağlığı, REST yanıtında ayrıca bağlantı ve son altı saniyelik tazelik |
| `mav_system_id` | MAVLink üzerinden doğrulanan sistem kimliği |
| `mission_frame_id`, `mission_north_m`, `mission_east_m`, `mission_down_m` | Açıkça yapılandırılmış ortak NED çerçevesine dönüştürülen ölçüm |

Mevcut enlem, boylam, irtifa ve batarya alanları korunur. Geçerli yerel
konum mevcutken ve EKF global konumu geçerli saymadığında irtifa yerel
`down_m` üzerinden alınır. İrtifa kaynağı yoksa alan boş kalabilir.
Bağlantı kesildiğinde son koordinatlar ve ölçüm zamanı saklanır.
ATLAS bunları **Güncel değil** olarak gösterir ve ortak konumu canlı
değer olarak kullanmaz. API erişimi kesilirse tarayıcı da son ölçümün
yaşını yerel olarak kontrol eder.

## Şema ve çerçeve kaydı

`011_px4_ned_telemetry.sql` dosyasını 009 uygulanmış veritabanına uygula.
010 görev hücresi migration’ı bu akış için gerekli değildir.

```bash
psql -v ON_ERROR_STOP=1 -f database/011_px4_ned_telemetry.sql
```

Her seri numarası için yerel orijinin ortak NED'deki konumunu ve yatay
dönüşünü `PX4_NED_FRAMES` JSON dosyasına yaz. Pozitif
`yaw_degrees` yerel kuzeyi ortak doğuya doğru döndürür. Dosyadaki MAVLink
kimliği, komut satırında beklenen ve bağlantıda okunan kimlikle eşleşir.
Çerçeve kaydı verilmediğinde araç konumu gösterilir ve ortak konum
alanları boş kalır. Her PX4 yerel orijinini oturum öncesi doğrula.
MAVSDK'nin bu konum akışı EKF orijin sıfırlama sayacı taşımadığı için
uçuş sırasında çerçeve değişirse ortak dönüşüm yeniden doğrulanmalıdır.

[GNSS'siz deneyin örnek kaydında](../simulation/ekf2-odometry/ned-frames.json)
üç araç da Gazebo dünya pozundan üretilen aynı NED eksenlerinde odometri
alır. Bu yüzden dönüşümler özdeşliktir. Araçların farklı kalkış
konumları odometriye zaten yansır. Her aracın odometrisi kendi kalkış
noktasında sıfırlanan bir kurulumda o aracın ortak NED ofseti ayrıca
girilmelidir.

## Uçtan uca doğrulama

[GNSS'siz üç SITL kurulumunu](px4-ekf2-odometry.md) kullan. İzole
Gazebo oturumunda odometri ve MAVSDK okuma bağlantılarını ayırmak için
PX4 konsolundan ikinci bir MAVLink kanalı aç. Komutları her aracın
çalışma dizininde çalıştır.

```bash
# instance=3, 4 ve 5 için tekrarla.
"$PX4_PACKAGE/bin/px4-mavlink" --instance "$instance" start \
  -u "$((14680 + instance))" -o "$((14640 + instance))" -t 127.0.0.1 -m onboard
```

| Seri | Sistem ID | PX4 örneği | Odometri UDP dinleyici | MAVSDK UDP dinleyici |
| --- | ---: | ---: | ---: | ---: |
| UAV-001 | 1 | 3 | 14543 | 14643 |
| UAV-002 | 2 | 4 | 14544 | 14644 |
| UAV-003 | 3 | 5 | 14545 | 14645 |

Odometriyi yerleşik `verify.py` testiyle gönder. Yerde telemetri
kontrolü için aynı odometri yayını şu şekilde sürekli çalıştırılabilir.

```bash
PYTHONPATH=simulation/ekf2-odometry python3 - <<'PY'
import time
from verify import Gazebo, SYSTEMS, Vehicle

gazebo = Gazebo()
fleet = [Vehicle(*row) for row in SYSTEMS]
last_heartbeat = 0
try:
    while True:
        now = time.monotonic()
        for vehicle in fleet:
            vehicle.read()
            if now - last_heartbeat >= 1:
                vehicle.heartbeat()
            pose = gazebo.sample(vehicle.model)
            if pose:
                vehicle.vision(pose, 0, 0.05)
        if now - last_heartbeat >= 1:
            last_heartbeat = now
        time.sleep(0.07)
finally:
    gazebo.close()
PY
```

Test veritabanı bağlantısını `DATABASE_URL` üzerinden ayarla ve üç
okuyucuyu başlat. Varsayılan 14540–14542 portlarını kullanan kurulumda
aynı çerçeve kaydı `px4_fleet.py` sürecine ortam değişkeniyle verilebilir.

```bash
export PX4_NED_FRAMES="$PWD/simulation/ekf2-odometry/ned-frames.json"
for id in 1 2 3; do
  python3 services/telemetry-service/px4_telemetry.py \
    --serial "UAV-00$id" --system-id "$id" \
    --address "udpin://127.0.0.1:$((14642 + id))" &
done
psql -c 'SELECT serial_number, mav_system_id, measurement_timestamp, position_valid,
                mission_north_m, mission_east_m FROM v_fleet_status ORDER BY serial_number'
curl -fsS -H "x-api-key: $VIEWER_API_KEY" "${GATEWAY_URL:-http://localhost:3000}/api/fleet"
```

ATLAS Filo sayfasında üç canlı satırı kontrol et. PX4 örneği 4'ün
okuma kanalını kapat, son `measurement_timestamp` ve NED değerlerinin
saklandığını ve diğer iki aracın güncellendiğini doğrula. Aynı kanalı
yeniden aç ve UAV-002 ölçüm zamanının ilerlediğini kontrol et.

```bash
"$PX4_PACKAGE/bin/px4-mavlink" --instance 4 stop -u 14684
"$PX4_PACKAGE/bin/px4-mavlink" --instance 4 start -u 14684 -o 14644 -t 127.0.0.1 -m onboard
```

[Üç araçlı kabul çıktısı](validation/px4-ned-live.txt).
