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
