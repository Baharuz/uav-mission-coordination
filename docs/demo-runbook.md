# Sunum günü canlı demo akışı

Bu akış Windows PowerShell içindir. Komutları depo kökünden çalıştırın.
Gerekenler: PostgreSQL, Node.js ve npm. Gizli şifre ve API anahtarlarını
Git'e eklemeyin; `.env` zaten yok sayılır.

## Bir kez kurulum

1. PostgreSQL yöneticisi olarak `uav_missions` veritabanını oluşturun.
2. Şema, mantık ve örnek veriyi sırayla yükleyin:

   ```powershell
   psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f database/001_schema.sql
   psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f database/002_logic.sql
   psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f database/003_seed.sql
   psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f database/007_px4_telemetry.sql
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
   `CREATE ROLE` adımlarını tekrarlamayın.

4. `services/api-gateway/.env.example` dosyasını aynı klasörde `.env`
   adıyla kopyalayın. `DATABASE_URL`, birbirinden farklı üç uzun API anahtarı
   ve `FRONTEND_ORIGIN` değerini ayarlayın. URL içindeki özel şifre
   karakterleri URL kodlaması gerektirir.
5. `services/api-gateway` ve `frontend` klasörlerinde ayrı ayrı `npm ci`
   çalıştırın.

## Sunumda başlatma

İki PowerShell penceresi açın:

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

## Üç dakikalık gösterim

1. Panelde dört özet kartını, görev listesini ve filo tablosunu gösterin.
2. `psql -U postgres -d uav_missions -v ON_ERROR_STOP=1 -f
   database/006_design_checks.sql` çalıştırın. Varlık ve nesne sayılarıyla
   dört geçersiz veri reddini gösterin.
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
