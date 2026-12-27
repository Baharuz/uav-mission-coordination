# GNSS'siz üç araçlı SITL taraması

Mevcut görev, atama, grid sahipliği ve hücre ziyaret sırası kullanılır.
Yerel mod `POST /api/missions/:id/sitl-grid` isteğinde
`coordinateFrame: "MISSION_NED"` ile seçilir. Üç aracın yerde, bağlı
ve aynı kayıtlı görev çerçevesinde geçerli bir NED ölçümü olması gerekir.
`northM` ve `eastM` plan alanının ortak görev çerçevesindeki
ofsetleridir. NED hücreleri enlem ve boylam olmadan saklanır. Varsayılan
global mod önceki API davranışını sürdürür.

## Kurulum ve çalıştırma

SITL için 010 ve 011 uygulandıktan sonra 012'yi uygula.

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/012_sitl_grid_ned.sql
```

[GNSS'siz PX4/Gazebo kurulumunu](px4-ekf2-odometry.md) ve [canlı NED
çerçeve kaydını](px4-ned-telemetry.md) kullan. Kabul koşusunun portları
aşağıdadır. Başlangıç noktaları Gazebo ENU'da sırasıyla `(0,0)`,
`(8,0)` ve `(0,8)` metreydi. Simüle odometri ve yerel kontrol için
aynı Gazebo dünya çerçevesi kullanıldı.

| Seri | PX4 örneği | MAV_SYS_ID | Odometri dinleyicisi | MAVSDK dinleyicisi |
| --- | ---: | ---: | ---: | ---: |
| UAV-001 | 6 | 1 | 14546 | 15246 |
| UAV-002 | 7 | 2 | 14547 | 15247 |
| UAV-003 | 8 | 3 | 14548 | 15248 |

Gazebo bölümünü `atlas-common-ned-grid` yap ve doğrulama odometri
besleyicisindeki `SYSTEMS` eşlemesini `(1, 14546, "x500_6")`,
`(2, 14547, "x500_7")`, `(3, 14548, "x500_8")` olarak ayarla.
PX4 başlatılırken üç araç için `EKF2_GPS_CTRL=0`,
`EKF2_EV_CTRL=3` ve `EKF2_HGT_REF=3` kullanılır.
Her araç için ilgili PX4 çalışma dizininden MAVSDK kanalını aç.

```bash
"$PX4_PACKAGE/bin/px4-mavlink" --instance "$instance" start \
  -u "$((15280 + instance))" -o "$((15240 + instance))" \
  -t 127.0.0.1 -m onboard -r 400000
for stream in ESTIMATOR_STATUS SYS_STATUS; do
  "$PX4_PACKAGE/bin/px4-mavlink" --instance "$instance" stream \
    -u "$((15280 + instance))" -s "$stream" -r 2
done
```

Üç okuyucu canlı NED yayımlarken [Mission Service
API'si](../services/mission-service/README.md) üzerinden görevi oluştur,
üç aracı ata ve etkinleştir. Ardından planı oluştur.

```bash
curl -fsS -H "x-api-key: $OPERATOR_API_KEY" -H 'Content-Type: application/json' \
  -d '{"coordinateFrame":"MISSION_NED","rows":3,"columns":2,"cellSizeM":3,"northM":5,"eastM":3}' \
  "$GATEWAY_URL/api/missions/$PX4_SITL_MISSION_ID/sitl-grid"
```

Aynı MAVLink portunda birden çok okuyucu başlatma. Pasif okuyucuları
durdurduktan sonra görevli okuyucuları başlat. Kabul koşusunda planlama
için ayrı bir MAVLink kanalı kullanıldı ve görevli okuyucular
başlatılmadan önce o kanal kapatıldı. Python ortamında mevcut
`px4-telemetry-requirements.txt` bağımlılıkları gerekir.

```bash
export PX4_NED_FRAMES="$PWD/simulation/ekf2-odometry/ned-frames.json"
export PX4_SITL_MISSION_ID
for id in 1 2 3; do
  python3 services/mission-service/sitl/fleet.py \
    --serial "UAV-00$id" --system-id "$id" \
    --address "udpin://127.0.0.1:$((15245 + id))" &
done
```

SITL yürütücüsü kalkış konumunu yerel çerçevede kaydeder. Ortak hedefleri
seri numarasına özgü dönüşümle yerel NED'e çevirir, MAVSDK Offboard ile
konum hedeflerini gönderir ve hücre ziyaretini 1 m üç boyutlu toleransla
doğrular. Altı hücreli kabul planında araçlara sırasıyla 8, 12 ve 16 m
kalkış yüksekliği verilir. Dönüş, yerel kalkış noktasının üzerinde
başlar. Dönüşte iniş komutundan önce konum hatası 0,5 m ve toplam hız 0,35 m/s altına düşer.
İniş ve motorların devreden çıkması doğrulandıktan sonra araç
çalışması `landed` olur. Konum veya offboard geçerliliğini kaybeden
yürütücü hücreyi ziyaret edilmiş saymaz. Bağlantı varsa yerinde iniş
komutu gönderir ve çalışmayı `interrupted` olarak kaydeder. Kabul koşusu
açık Gazebo dünyasında yürütülür.

Hareket sırasında ATLAS Filo sayfasında her araç için canlı NED ve
ilerleyen zaman damgasını izle. Plan ilerlemesini
`GET /api/missions/:id/sitl-grid` üzerinden, hava örneklerini
PostgreSQL üzerinden doğrula.

```sql
SELECT d.serial_number, count(*) AS airborne_samples,
       round((max(t.mission_north_m)-min(t.mission_north_m))::numeric, 2) AS north_range_m
FROM telemetry t JOIN drones d ON d.id = t.drone_id
WHERE t.mission_id = :mission_id AND t.position_valid AND t.mission_down_m < -2
GROUP BY d.serial_number ORDER BY d.serial_number;
```

[Kabul koşusunun çıktısı](validation/px4-ned-grid.txt) araç başına canlı
yatay hareketi, hücre ziyaretlerini, iniş sapmasını ve son uçuşun PX4
füzyon sayaçlarını içerir. İniş sapmaları araçların bu koşudaki kalkış
konumlarına göre hesaplandı.
