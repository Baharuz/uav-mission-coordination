# Mission Service

Uygulama katmanı görev oluşturma, listeleme, İHA atama, durum değiştirme,
tamamlama, iptal ve geçmiş sorgularını yürütür. API Gateway HTTP
yetkilendirmesini yapar. `domain/mission.js` girişleri ve durum geçişlerini
doğrular. `MissionRepository` SQL işlemlerini ve `assign_drone` /
`complete_mission` prosedür çağrılarını yürütür.

PostgreSQL kurulumundan sonra [007 numaralı migration'ı](../../database/007_mission_status_history.sql)
uygulayın. Bu klasörde `.env.example` dosyasını `.env` olarak kopyalayıp
`DATABASE_URL` değerini ayarlayın, sonra servisi başlatın:

```sh
npm ci
npm test
npm start
```

Servis varsayılan olarak `127.0.0.1:3001` adresinde dinler. API Gateway
varsayılan olarak bu adresi kullanır. Dış istemciler görev uçlarına
Gateway üzerinden erişir.

Tetikleyiciyi örnek veri yüklenmiş PostgreSQL veritabanında depo kökünden
doğrulayın:

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f scripts/verify-mission-history.sql
```

```text
NOTICE: Mission creation records initial planned status: OK
NOTICE: Metadata and unchanged status updates do not create history: OK
NOTICE: Real status transition produces exactly one history row: OK
ROLLBACK
```

SQL kontrolü eklediği satırları geri alır. Gateway uçları, örnek istekler
ve uçtan uca test için [mimari kılavuza](../../docs/architecture.md) bakın.

## Üç PX4 SITL aracıyla grid görevi

`010_sitl_mission_grid.sql` tabloları ve ardından `012_sitl_grid_ned.sql` uygulanır. Grid şeması her araç için yürütme durumunu ve
hücre başına sahiplik, ziyaret sırası ve ziyaret zamanını saklar.
`POST /api/missions/:id/sitl-grid` etkin ve üç hazır PX4 aracına atanmış bir
görev için planı oluşturur. `GET /api/missions/:id/sitl-grid` aynı planı
güncel ilerlemeyle okur. Uçuşu başlatmak için yerel SITL çalıştırıcısı
açıkça görev kimliğiyle başlatılır. [Kurulum ve canlı kabul testi](../../docs/px4-sitl-sweep.md)

GNSS'siz tarama için `012_sitl_grid_ned.sql` sonrasında plan isteğinde
`coordinateFrame: "MISSION_NED"` kullan. [Ortak çerçeve, uçuş ve kabul
testi komutları](../../docs/px4-ned-grid.md).
