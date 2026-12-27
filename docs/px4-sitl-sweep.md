# Üç PX4 SITL aracıyla canlı görev kabul testi

Bu akış yalnızca yerel Gazebo/PX4 SITL içindir. Mission Service, görev
alanının yerel kuzey/doğu koordinatlarındaki grid'ini üretir. Hücre
merkezlerini UAV-001'in yerdeki son ölçümünü referans alarak PX4'ün
kullanacağı GPS noktalarına dönüştürür. Satırlar üç araca şerit halinde
dağıtılır ve ziyaret sırası her şeritte zikzak ilerler. Araçlar 8, 12 ve
16 metrelik ayrı seyir irtifaları kullanır. Hücre tamamlanması, merkezine
ulaşmayı ifade eder.

Önce [üç araçlı SITL kılavuzundaki](px4-sitl-fleet.md) ortamı kurun.
Portlar aynı kalır. PX4 kaynak portları 14580–14582, MAVSDK alım portları
14540–14542 ve sistem kimlikleri 1–3'tür. Mission Service, API Gateway
ve PX4 okuyucuları aynı örnek veritabanını kullanmalıdır.

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/009_telemetry_event_id.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/010_sitl_mission_grid.sql
```

## Beş adım

1. **Planla.** Ayrı örnek veritabanında üç aracın bağlı ve yerde olduğunu
   `GET /api/fleet` üzerinden kontrol edin. Yeni bir görev oluşturun,
   `assign_drone` ile üç aracı o göreve atayın ve görevi etkinleştirin.
   Örnek veride bir aracı tutan başlangıç görevi varsa test veritabanında
   önce o görevi kapatın. Operatör anahtarıyla grid'i oluşturun:

   ```sh
   curl --fail-with-body -sS -X POST \
     "$GATEWAY_URL/api/missions/$MISSION_ID/sitl-grid" \
     -H "x-api-key: $OPERATOR_API_KEY" -H 'Content-Type: application/json' \
     -d '{"rows":3,"columns":2,"cellSizeM":6}'
   ```

   Beklenti, üç ayrı sahip ve toplam altı hücredir. İsteğe bağlı `northM` ve
   `eastM` değerleri grid merkezlerini başlangıç noktasına göre öteleyebilir.

2. **Kalk ve hücreleri ziyaret et.** Standart `px4_fleet.py` sürecini durdurun
   ve aynı MAVSDK bağlantılarını devralan Mission Service yürütücüsünü
   başlatın. Gazebo ve PX4 örnekleri çalışmaya devam eder:

   ```sh
   export PX4_SITL_MISSION_ID="$MISSION_ID"
   python -B services/mission-service/sitl/fleet.py
   ```

   Çalıştırıcı kalkıştan sonra rota noktalarını tek tek PX4'e gönderir.
   Bir nokta ancak ölçülen konum hücre merkezine ve hedef irtifaya yaklaşık
   2 metre yaklaştığında ziyaret edilmiş sayılır. İlerleme
   `GET /api/missions/:id/sitl-grid` üzerinden okunur.

3. **Dön ve in.** Son hücreden sonra her araç PX4 Return-to-Launch
   moduna geçer. İniş ve disarm doğrulanınca araç durumu `landed` olur.
   Aşağıdaki doğrulama üç kalkışı, PostgreSQL hücrelerini ve üç inişi kontrol eder:

   ```sh
   python -B scripts/verify-sitl-grid.py "$MISSION_ID"
   ```

4. **Tek aracı kes.** Yürütücü telemetri okuyucularını açık tutar.
   Aşağıdaki testi başlatın. İlk `READY` satırında yalnızca UAV-002'ye ait
   PX4 instance 1 sürecini durdurun:

   ```sh
   python -B scripts/verify-px4-fleet.py --reconnect
   ```

   Test PostgreSQL ve REST üzerinden UAV-002'nin son ölçümünün sabit
   kaldığını ve diğer iki akışın güncellenmeye devam ettiğini ölçer.

5. **Yeniden bağlan.** İkinci `READY` satırından sonra instance 1'i
   [mevcut modele bağlanma komutuyla](px4-sitl-fleet.md#bağlantı-kesme-doğrulaması)
   yeniden çalıştırın. Aynı seri numarası altında yeni örnek gelmelidir.
   Operatör isterse bütün araçlar indikten sonra mevcut
   `POST /api/missions/:id/complete` ucuyla görevi kapatabilir.

Kopma doğrulaması inişlerden sonra yapılır. Uçuş sırasındaki iletişim
kaybında yürütücü koşuyu `interrupted` olarak işaretler ve ziyaret
kayıtlarını korur. Bağlantı varken kesintide dönüş komutu denenir. Tekrar
bağlanma telemetriyi geri getirir. Kesilmiş uçuşun yeniden başlatılması
yeni, açıkça planlanmış bir koşu gerektirir.

[Canlı kabul çıktısı](validation/px4-sitl-sweep.txt)
