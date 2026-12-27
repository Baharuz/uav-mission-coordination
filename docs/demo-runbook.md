# Sunum günü canlı demo akışı

Kurulu Ubuntu sunum ortamında doğrudan [hızlı kontrole](#sunum-bilgisayarında-hızlı-kontrol-ubuntu) geçin. Manuel kurulum için Windows PowerShell komutlarını depo kökünden çalıştırın.
Gerekenler: PostgreSQL, Node.js ve npm. Gizli şifre ve API anahtarlarını
Git'e eklemeyin; `.env` zaten yok sayılır.

## Bir kez kurulum (Windows PowerShell)

1. PostgreSQL yöneticisi olarak `uav_missions` veritabanını oluşturun.
2. Şema, mantık ve örnek veriyi sırayla yükleyin:

   ```powershell
   psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f database/001_schema.sql
   psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f database/002_logic.sql
   psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f database/003_seed.sql
   ```

3. `psql -U postgres -d uav_missions` içinde rolleri oluşturun ve şifreleri
   etkileşimli olarak verin:

   ```sql
   CREATE ROLE uav_app LOGIN;
   CREATE ROLE uav_viewer LOGIN;
   \password uav_app
   \password uav_viewer
   \q
   ```

   Ardından `psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f
   database/004_permissions.sql` komutunu çalıştırın. Roller zaten varsa
   `CREATE ROLE` adımlarını tekrarlamayın. Yetkilerden sonra
   `psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f database/007_mission_status_history.sql`
   komutunu bir kez çalıştırın. Ardından aynı yöneticiyle
   `database/008_px4_telemetry.sql` ve `database/009_telemetry_event_id.sql` dosyalarını uygulayın. Ana teslim şeması
   9 tablo içerir. Güncel panel için 011, 013 ve 015 dosyalarını da sırayla
   uygulayın. Böylece görev devri geçmişiyle 10 tablo oluşur. Hücre planlaması için
   010 ve 012 eklendiğinde sunumdaki 12 tabloluk `grid` kurulumu oluşur. SITL eklentilerini
   de gösterecekseniz [kurulum sırasını](../database/README.md#select-the-schema-before-starting-the-services)
   izleyerek 16 tabloya geçin.

4. Mission Service ve varsa Telemetry Service için `.env.example` dosyasını
   `.env` olarak kopyalayın ve `DATABASE_URL` değerini ayarlayın. URL içindeki
   özel şifre karakterleri URL kodlaması gerektirir. API Gateway'in `.env`
   dosyasında üç farklı API anahtarını ve `FRONTEND_ORIGIN` değerini ayarlayın.
5. `services/mission-service`, `services/api-gateway` ve `frontend`
   klasörlerinde ayrı ayrı `npm ci` çalıştırın. Telemetriyi gösterecekseniz
   `services/telemetry-service` için de aynı kurulumu yapın.

## Sunum bilgisayarında hızlı kontrol (Ubuntu)

Hazır ATLAS çalışma ortamında depo kökünden sırayla çalıştırın. Panel açıksa
ilk satırı atlayın. Servislerin durumunu `./scripts/start-all.sh status --no-wait` ile
görebilirsiniz.

```bash
./scripts/start-all.sh start --headless --no-wait
./scripts/check-presentation.sh
```

Başlatıcı Gazebo'yu arka planda açar. Görüntülü Gazebo için ilk başlatmada
`--headless` seçeneğini kaldırın. Panel adresini başlangıç çıktısından alın.
Aktif bir görevi başlatmadan hava kartını ve sistem durumunu kontrol edin.
SOAP ve gRPC kontrolleri filoyu okur. Open-Meteo canlı internet ister.
Sunum sırasında tam `verify-architecture.py` testini çalıştırmayın.
Varsayılan mod örnek görev oluşturur ve RabbitMQ'ya mesaj yollar.

Son adım Mission Service'in `.env` dosyasındaki bağlantıyla şemayı otomatik tanır.
Hücre planlama eklentili panelde `grid` ve 12 tablo beklenir. Dört hatalı veri
denemesi işlem sonunda geri alınır. İşlem yeni görev veya telemetri oluşturmaz.
Yerel ortamda PostgreSQL istemcisi PATH üzerinde yoksa betik taşınabilir istemciyi kullanır.

## Bileşenleri ayrı başlatma (PowerShell)

Her bileşeni ayrı bir PowerShell penceresinde başlatın:

```powershell
cd services/mission-service
npm start
```

```powershell
cd services/api-gateway
npm start
```

```powershell
cd frontend
npm run dev -- --port 5173 --strictPort
```

Tarayıcıda `http://localhost:5173` adresini açın ve izleyici anahtarını
girin. Örnek veri yüklüyse 3 İHA, 1 aktif görev ve 1 açık uyarı görünür.
`/api/health` yalnızca API sürecinin açık olduğunu gösterir; veritabanı
bağlantısını doğrulamak için panelin veri yüklemesini kullanın.

## Yedekten dönüşü gösterme

[Doğrulama kaydında](validation/postgresql-profiles.txt) önce kurulumun başlığını,
ardından kaynak ve hedefin sonuçlarını açın. SITL örneğinde üç yetki olayını
ve iki ayrı araç sonucunu gösterin. Testi Linux üzerinde yeniden çalıştırmak
için [geçici PostgreSQL kurulumunu](../database/README.md#backup-and-restore-verification)
kullanın. Bu işlem ayrı bir test kümesi oluşturur.

## Üç dakikalık gösterim

1. Panelde dört özet kartını, görev listesini ve filo tablosunu gösterin.
2. `psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f
   database/006_design_checks.sql` çalıştırın. Varlık ve nesne sayılarıyla
   dört geçersiz veri reddini gösterin. Betik 9, 10, 12 ve 16 tabloyu otomatik tanır. Belirli bir şemayı zorunlu tutmak için `-v profile=grid` gibi bir değer ekleyin.
3. `psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f
   database/005_performance_demo.sql` çalıştırın. İndeks taraması ve
   karşılaştırma planındaki scan/buffer/süre alanlarını gösterin. Bu dosya
   ürettiği verileri geri alır.
4. `SELECT * FROM v_users_masked;` sorgusunda e-postaların maskeli olduğunu
   gösterin. API'de izleyici anahtarıyla `/api/users` isteği `403` döner.
5. Sunumun son slaydındaki herkese açık GitHub bağlantısını açın.

## Sunum öncesi kısa kontrol

- PostgreSQL ve API çalışıyor; panel izleyici anahtarıyla yükleniyor.
- `006_design_checks.sql` hata vermeden bitiyor.
- Sunum şablonu uygulanmış ve bağlantı metin olarak görünür.
- Ekip Trello kullanıyorsa gerçek, herkese açık bağlantısı eklenmiş.

Camel, WSDL, UDDI ve RabbitMQ demoları için [uçtan uca doğrulama kılavuzunu](architecture.md) kullanın.

Ubuntu, yedekleme, performans ve jUDDI sonuçları [doğrulama dizininde](validation/README.md) listelenir.
