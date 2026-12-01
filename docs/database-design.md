# Veritabanı tasarımı

Proje, PostgreSQL üzerinde sekiz varlık kullanır. Operasyonel tablolar
`database/001_schema.sql` dosyasında, sorgu katmanı ve yordamlar
`database/002_logic.sql` dosyasındadır.

```mermaid
erDiagram
    roles ||--o{ users : has
    users ||--o{ missions : creates
    users ||--o{ mission_assignments : operates
    missions ||--o{ mission_assignments : includes
    drones ||--o{ mission_assignments : assigned_to
    missions ||--o{ waypoints : follows
    drones ||--o{ telemetry : reports
    missions o|--o{ telemetry : contextualizes
    drones ||--o{ alerts : raises
    missions o|--o{ alerts : contextualizes

    roles {
      bigint id PK
      text name UK
    }
    users {
      bigint id PK
      bigint role_id FK
      text email UK
      text display_name
    }
    drones {
      bigint id PK
      text serial_number UK
      text name
      text model
      text status
      int battery_percent
    }
    missions {
      bigint id PK
      bigint created_by FK
      text name
      text status
      timestamptz started_at
      timestamptz completed_at
    }
    mission_assignments {
      bigint mission_id PK,FK
      bigint drone_id PK,FK
      bigint operator_id FK
      timestamptz assigned_at
    }
    waypoints {
      bigint id PK
      bigint mission_id FK
      int sequence_no
      numeric latitude
      numeric longitude
      numeric target_altitude_m
    }
    telemetry {
      bigint id PK
      bigint drone_id FK
      bigint mission_id FK
      timestamptz recorded_at
      numeric altitude_m
      int battery_percent
    }
    alerts {
      bigint id PK
      bigint drone_id FK
      bigint mission_id FK
      text severity
      text message
      timestamptz resolved_at
    }
```

## Normalizasyon kararı

- **1NF:** Her alan tek bir değer taşır. Bir görevin rota noktaları ayrı
  `waypoints` satırlarıdır; İHA ve operatör listeleri bir metin alanında tutulmaz.
- **2NF:** Çoktan çoğa görev–İHA ilişkisi `mission_assignments` üzerinden
  çözülür. Birleşik anahtar `(mission_id, drone_id)` tekrar atamayı engeller;
  `operator_id` bütün atamaya aittir.
- **3NF:** Rol adı `users` içinde tekrarlanmaz; `roles` tablosuna bağlanır.
  İHA modeli, seri numarası ve güncel durumu `drones` tablosunda; görev adı ve
  yaşam döngüsü `missions` tablosunda tutulur. View'lardaki araç sayısı ve
  görev süresi hesaplanır, kalıcı kopya olarak saklanmaz.
- `telemetry.battery_percent` geçmişte ölçülen değerdir;
  `drones.battery_percent` güncel işletim değeridir. Bu iki alan farklı zamanı
  temsil ettiği için bilinçli olarak ayrı tutulur.

## Bütünlük stratejisi

| Kısıt türü | Örnek |
| --- | --- |
| Birincil anahtar | Tüm varlıkların `id` alanı; atamada birleşik anahtar |
| Yabancı anahtar | `mission_assignments.drone_id → drones.id` |
| Benzersizlik | `drones.serial_number`, `users.email`, `(mission_id, sequence_no)` |
| Zorunluluk | İHA adı, seri numarası, model, görev adı ve ilişkisel anahtarlar |
| CHECK | Batarya `0..100`, koordinat aralıkları, geçerli durumlar, tarih sırası |

`database/006_design_checks.sql` katalog sayımlarını ve geçersiz veri ekleme
denemelerini çalıştırır. İşlem sonunda `ROLLBACK` kullanır. Sorgu performansı
için indeksler ve tekrar üretilebilir planlar
[`performance-results.md`](../database/performance-results.md) içindedir.

PostgreSQL 18 üzerinde yapılan kontrolde 8 tablo, 19 `CHECK`, 10 yabancı
anahtar, 39 `NOT NULL`, 8 birincil anahtar ve 4 benzersizlik kısıtı sayıldı.
Aynı kontrolde 6 view, 2 procedure ve 2 fonksiyon doğrulandı. Sayılar şema
değiştikçe yeniden ölçülmelidir; `006_design_checks.sql` bunun için kullanılır.
