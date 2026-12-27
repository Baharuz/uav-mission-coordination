# Üç PX4 SITL aracıyla GNSS'siz yerel rota

Gazebo'nun `/world/default/pose/info` konumunu okuyan test betiği ENU
koordinatlarını NED'e çevirip her araca MAVLink 2
`VISION_POSITION_ESTIMATE` gönderir. EKF2, yatay konum ve yüksekliği bu
ölçümden alır. GNSS füzyonu parametreyle kapatılır. Gazebo'nun simüle
GNSS sensörü çalışmaya devam edebilir. Test sırasında kestiricinin hangi
kaynakları kullandığı PX4 ULog üzerinden kontrol edildi. [PX4 dış konum
kestirimi](https://docs.px4.io/v1.18/en/ros/external_position_estimation).

| Seri | PX4 örneği | Gazebo modeli | ENU başlangıcı (m) | MAV_SYS_ID | PX4 UDP kaynak / dinleyici |
| --- | ---: | --- | --- | ---: | --- |
| UAV-001 | 3 | x500_3 | (0, 0) | 1 | 14583 / 14543 |
| UAV-002 | 4 | x500_4 | (8, 0) | 2 | 14584 / 14544 |
| UAV-003 | 5 | x500_5 | (0, 8) | 3 | 14585 / 14545 |

## Çalıştırma

Ubuntu'da ROS Jazzy ve mevcut PX4/Gazebo paketini kullan. `PX4_PACKAGE`
değeri `bin/px4` ve `share/gz` içeren paket dizinidir. Aşağıdaki
değişkenleri her terminalde ayarla. Yeni Gazebo bölümü ve 3–5 numaralı
örnekler mevcut 0–2 numaralı filodan ayrıdır.

```bash
export PX4_PACKAGE=/path/to/opt/px4-gazebo
export PX4_TEST_DIR=/tmp/atlas-ekf2-vision
export GZ_PARTITION=atlas-ekf2-vision
mkdir -p "$PX4_TEST_DIR"/{log,fuel,session}
source /opt/ros/jazzy/setup.bash
export GZ_LOG_PATH="$PX4_TEST_DIR/log"
```

Birinci terminalde Gazebo'yu başlat.

```bash
export GZ_SIM_RESOURCE_PATH="$PX4_PACKAGE/share/gz/models:$PX4_PACKAGE/share/gz/worlds"
export GZ_SIM_SERVER_CONFIG_PATH="$PX4_PACKAGE/share/gz/server.config"
export GZ_SIM_SYSTEM_PLUGIN_PATH="$PX4_PACKAGE/lib/gz/plugins"
export GZ_HOMEDIR="$PX4_TEST_DIR"
export GZ_FUEL_CACHE_PATH="$PX4_TEST_DIR/fuel"
gz sim -s -r --record-path "$PX4_TEST_DIR/session" "$PX4_PACKAGE/share/gz/worlds/default.sdf"
```

Her araç için ayrı terminalde çalıştır. İlk satırdaki eşlemeyi ikinci
araç için `instance=4 sysid=2 pose=8,0,0,0,0,0` ve üçüncü araç için
`instance=5 sysid=3 pose=0,8,0,0,0,0` olarak değiştir.

```bash
instance=3 sysid=1 pose=0,0,0,0,0,0
mkdir -p "$PX4_TEST_DIR/vehicle-$instance"
cd "$PX4_TEST_DIR/vehicle-$instance"
ln -sfn "$PX4_PACKAGE/etc" etc
export PX4_GZ_STANDALONE=1 PX4_SYS_AUTOSTART=4001
export PX4_SIM_MODEL=gz_x500 PX4_GZ_WORLD=default
export PX4_GZ_MODEL_POSE="$pose" PX4_PARAM_MAV_SYS_ID="$sysid"
export PX4_PARAM_EKF2_GPS_CTRL=0 PX4_PARAM_EKF2_EV_CTRL=3
export PX4_PARAM_EKF2_HGT_REF=3 PX4_PARAM_EKF2_EV_NOISE_MD=0
export PX4_PARAM_COM_RC_IN_MODE=4
"$PX4_PACKAGE/bin/px4" -i "$instance" -d
```

Depo kökünden test sürücüsünü çalıştır.

```bash
python3 -m venv "$PX4_TEST_DIR/venv"
"$PX4_TEST_DIR/venv/bin/python" -m pip install -r simulation/ekf2-odometry/requirements.txt
set -o pipefail
"$PX4_TEST_DIR/venv/bin/python" -u simulation/ekf2-odometry/verify.py \
  --csv "$PX4_TEST_DIR/ekf2-flight.csv" | tee "$PX4_TEST_DIR/ekf2-flight.log"
```

Betik üç araçta EKF2 parametrelerini okur, offboard moda geçer ve 2 m
irtifaya kalkar. Her senaryo için aynı dört yerel NED hedefini izler.
Her hedefe üç saniye ayrılır, senaryolar arasında nominal ölçümle
başlangıç konumuna dönülür. Sonunda üç araç iniş yapar. ULog kaydında
`vehicle_status.arming_state == 2` aralığındaki `estimator_status_flags`
örnekleri PyULog ile sayıldı.

## Ölçümler

Tablodaki aralıklar üç aracın ayrı sonuçlarının en düşük ve en yüksek
değeridir. Kestirim RMSE'si EKF2 ile Gazebo referansı arasındaki yatay
mesafeden, rota RMSE'si Gazebo konumu ile etkin hedef arasındaki yatay
mesafeden hesaplandı. Rota RMSE'sine hedef değişikliklerinden hemen
sonraki hareket de dahildir. Son sütun araç başına EKF2 yatay belirsizlik
medyanlarının aralığıdır.

| Senaryo | Odometriye uygulanan değişiklik | Kestirim RMSE (m) | Rota RMSE (m) | EKF2 yatay belirsizlik (m) |
| --- | --- | ---: | ---: | ---: |
| Referans | Standart sapma bildirimi 0,05 m | 0,168–0,171 | 1,142–1,144 | 0,055 |
| Sabit hata | Kuzeye +0,80 m ofset | 0,796–0,800 | 1,235–1,237 | 0,055 |
| Gecikme | Poz ölçümü 350 ms arabelleğe alındı | 0,946–0,949 | 1,344–1,346 | 0,055 |
| Belirsizlik | Bildirilen standart sapma 0,05 m'den 0,60 m'ye çıktı | 0,298–0,306 | 1,345–1,352 | 0,227 |

Sabit hata ve gecikme gerçek kestirim sapmasını artırdı. EKF2’nin
bildirdiği yatay belirsizlik bu iki koşulda yaklaşık 0,055 m kaldı.
Kovaryans senaryosunda poz girdisine gürültü eklenmedi. Artan bildirilen
belirsizlik, EKF2’nin çıktısında da görüldü. Gecikme senaryosunda eski
pozlar MAVLink ölçüm zamanı alanı sıfır bırakılarak gönderildi. Sonuç,
yakalama zamanı ile gecikme telafisi yapılan bir sistemi temsil etmez.

Üç araç iniş komutunu kabul etti ve arm durumundan çıktı. ULog'da
UAV-001, UAV-002 ve UAV-003 için arm aralığındaki sırasıyla 110, 108 ve
109 örneğin tümünde dış konum ve dış yükseklik füzyonu aktifti. GNSS
konum, hız, yükseklik ve yön füzyonu sayaçları sıfırdı.

Bu ölçümler sabit sırada yürütülen tek bir simülasyon koşusuna aittir.
Gazebo poz verisi hem nominal ölçüm girdisi hem referans olarak
kullanıldı. [Konsol ve ULog özeti](validation/px4-ekf2-odometry.txt),
[1.947 satır ham ölçüm](validation/px4-ekf2-odometry.csv).
