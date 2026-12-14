# Ubuntu'da üç PX4 SITL telemetri akışı

ATLAS çalışma dalına, `gazebo-live-telemetry` dalındaki MAVSDK okuyucu ve
üç bağımsız süreçli başlatıcı uyarlandı. Her okuyucu UDP bağlantısındaki
autopilot sistem kimliğini doğrular ve veritabanındaki aracı seri
numarasıyla bulur. Bağlantı kaybı yalnızca ilgili aracın `px4_connected`
alanını değiştirir. Son ölçüm ve zaman damgası korunur. Görev durumunu
Mission Service yönetir. PX4 uçuş bilgisi ayrı `px4_in_air` alanındadır.

| PX4 örneği | Model | `MAV_SYS_ID` | PX4 UDP kaynak → MAVSDK dinleme | Seri |
| --- | --- | --- | --- | --- |
| `-i 0` | `x500_0` | 1 | 14580 → 14540 | UAV-001 |
| `-i 1` | `x500_1` | 2 | 14581 → 14541 | UAV-002 |
| `-i 2` | `x500_2` | 3 | 14582 → 14542 | UAV-003 |

MAVSDK dinleyicileri `127.0.0.1` üzerinde çalışır. Bu eşleme PX4'ün
örneğe göre artan varsayılan Onboard MAVLink portlarını kullanır.
[PX4 çoklu araç kurulumu](https://docs.px4.io/main/en/sim_gazebo_gz/multi_vehicle_simulation) · [PX4 SITL paketleri ve portlar](https://docs.px4.io/main/en/simulation/px4_sitl_prebuilt_packages)

## Ubuntu başlatma komutları

PostgreSQL ve Gateway için [ana README'deki](../README.md) kurulumu tamamlayın.
Üç örnek seri numarası `003_seed.sql` ile oluşturulur. PostgreSQL sahibi
olarak:

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/008_px4_telemetry.sql
```

Doğrulamada yerel PX4 Gazebo SITL paketi ve Ubuntu 24.04 üzerindeki
Gazebo Harmonic 8.15.0 kullanıldı. Aşağıdaki `PX4_ROOT` değişkenini
`bin/px4`, `etc` ve `share/gz` dizinlerini içeren paket yoluna ayarlayın.
ROS Jazzy ile sağlanan Gazebo CLI kullanılıyorsa Gazebo terminalinde
`source /opt/ros/jazzy/setup.bash` çalıştırın.

Her simülasyon terminalinde aynı değerleri ayarlayın:

```sh
export PX4_ROOT=/path/to/px4-gazebo
export RUN_DIR="$(pwd)/.px4-run"
export GZ_PARTITION=atlas-px4-fleet
mkdir -p "$RUN_DIR"/{log,fuel,session}
export GZ_LOG_PATH="$RUN_DIR/log"
```

Gazebo terminalinde ortak dünyayı başlatın:

```sh
export GZ_SIM_RESOURCE_PATH="$PX4_ROOT/share/gz/models:$PX4_ROOT/share/gz/worlds"
export GZ_SIM_SERVER_CONFIG_PATH="$PX4_ROOT/share/gz/server.config"
export GZ_HOMEDIR="$RUN_DIR" GZ_FUEL_CACHE_PATH="$RUN_DIR/fuel"
gz sim -s -r --record-path "$RUN_DIR/session" "$PX4_ROOT/share/gz/worlds/default.sdf"
```

Aşağıdaki komutları üç ayrı terminalde çalıştırın. İlk satırı sırayla
`instance=0 pose=0,0`, `instance=1 pose=3,0` ve `instance=2 pose=0,3`
olarak kullanın.

```sh
instance=0 pose=0,0
mkdir -p "$RUN_DIR/vehicle-$instance"
cd "$RUN_DIR/vehicle-$instance"
ln -sfn "$PX4_ROOT/etc" etc
PX4_GZ_STANDALONE=1 PX4_SYS_AUTOSTART=4001 PX4_SIM_MODEL=gz_x500 \
  PX4_GZ_WORLD=default PX4_GZ_MODEL_POSE="$pose" \
  PX4_PARAM_MAV_SYS_ID=$((instance + 1)) "$PX4_ROOT/bin/px4" -i "$instance" -d
```

Depo kökünde MAVSDK okuyucularını başlatın. `DATABASE_URL` aynı yerel
veritabanına işaret etmelidir. Okuyucu, varsa
`services/telemetry-service/.env` dosyasından da bu ayarı okur.

```sh
python3 -m venv .px4-run/venv
source .px4-run/venv/bin/activate
python -m pip install -r services/telemetry-service/px4-telemetry-requirements.txt
python -B services/telemetry-service/px4_fleet.py
```

## Bağlantı kesme doğrulaması

`DATABASE_URL`, Gateway'in `VIEWER_API_KEY` değeri ve gerekirse
`GATEWAY_URL` değerini doğrulama terminaline aktarın:

```sh
python -B scripts/verify-px4-fleet.py --reconnect
```

İlk `READY` satırından sonra yalnızca instance 1 terminalinde Ctrl+C kullanın.
Gazebo, okuyucular ve diğer iki PX4 örneği çalışmaya devam etsin. Test,
`telemetry` satır sayılarını, `v_latest_telemetry` son ölçümünü ve
`/api/fleet` yanıtını seri numarasıyla eşler. Kesinti görüldükten sonra
iki saniye arayla dört gözlem alır. Kesilen aracın son ölçümü ile satır
sayısı sabit kalmalı, iki aktif aracın her gözlemde satır sayısı ve son
ölçüm zamanı artmalıdır.

İkinci `READY` satırından sonra aynı Gazebo modeliyle yeniden bağlanmak için
instance 1'in çalışma dizininde:

```sh
PX4_GZ_STANDALONE=1 PX4_SYS_AUTOSTART=4001 PX4_SIM_MODEL=gz_x500 \
  PX4_GZ_WORLD=default PX4_GZ_MODEL_NAME=x500_1 PX4_PARAM_MAV_SYS_ID=2 \
  "$PX4_ROOT/bin/px4" -i 1 -d
```

Yerel testte UAV-002'nin son ölçümü ve 44 telemetri satırı kesinti boyunca
sabit kaldı. UAV-001 ve UAV-003 için en uzun örnekleme aralıkları sırasıyla
1,123 ve 1,051 saniye oldu. Test ayrı bir veritabanında, Gateway
`http://127.0.0.1:3300` üzerinden, yerdeki üç simülasyon aracıyla yürütüldü.
UAV-002 yeniden başlatılınca üç araç tekrar bağlı göründü.

[Ham doğrulama çıktısı](validation/px4-three-sitl.txt)

### Güncel dalda tekrar testi

`5447991` commit'inde üç çalışan PX4 örneği aynı Gazebo dünyasında yeniden
kullanıldı. Okuyucular depo kökünden `px4_fleet.py` ile yeniden başlatıldı.
Ölçümler PostgreSQL 16.16 üzerindeki ayrı `atlas_px4_fleet_5447991`
veritabanına yazıldı. Bu veritabanına 001–004 ve 007–009 uygulandı.
Mission Service 3601, API Gateway 3600 portunda çalıştırıldı. Kontrol
komutu, test bağlantısı ve izleyici anahtarı ortamdayken şuydu:

```sh
GATEWAY_URL=http://127.0.0.1:3600 python3 -B -u scripts/verify-px4-fleet.py --reconnect
```

UAV-002 kesinti boyunca 15 satırda kaldı. Son ölçümü
`12:13:50.065929+03:00` olarak korundu. Diğer iki aracın en uzun örnekleme
aralığı sırasıyla 1,079 ve 1,041 saniyeydi. Yeniden bağlantıda UAV-002'nin
aynı seri numarasına 16. satır yazıldı ve üçü de bağlı göründü.
[Komutlar ve canlı test çıktısı](validation/px4-three-sitl-reconnect-5447991.txt)

GNSS'siz NED telemetrisi için [PostgreSQL migration, ortak görev çerçevesi
ve ATLAS doğrulaması](px4-ned-telemetry.md).
