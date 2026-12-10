# Veritabanı tasarımı

Ana teslim şeması **9 tablo** içerir. İlk sekiz tablo `001_schema.sql` ile,
`mission_status_history` ise `007_mission_status_history.sql` ile oluşturulur.
`008_px4_telemetry.sql`, `drones` tablosuna PX4 bağlantı alanları ekler ve
filo görünümünü günceller. `009_telemetry_event_id.sql` isteğe bağlı olay UUID alanını ekler. SITL grid çalışmasının iki tablosu ayrı bir
geliştirmedir. Aşağıdaki diyagram ve ölçümler ana teslim şemasına aittir.

```mermaid
erDiagram
    roles ||--o{ users : has
    users ||--o{ missions : creates
    users ||--o{ mission_assignments : operates
    missions ||--o{ mission_assignments : includes
    drones ||--o{ mission_assignments : assigned_to
    missions ||--o{ waypoints : follows
    missions ||--o{ mission_status_history : records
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
      timestamptz created_at
    }
    drones {
      bigint id PK
      text serial_number UK
      text name
      text model
      text status
      int battery_percent
      timestamptz created_at
      boolean px4_connected
      boolean px4_in_air
      timestamptz px4_last_seen
    }
    missions {
      bigint id PK
      bigint created_by FK
      text name
      text status
      timestamptz started_at
      timestamptz completed_at
      timestamptz created_at
    }
    mission_status_history {
      bigint id PK
      bigint mission_id FK
      text previous_status
      text new_status
      timestamptz changed_at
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
      numeric latitude
      numeric longitude
      uuid event_id UK
      numeric altitude_m
      int battery_percent
    }
    alerts {
      bigint id PK
      bigint drone_id FK
      bigint mission_id FK
      text severity
      text message
      timestamptz raised_at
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
  görev süresi hesaplanır, kalıcı kopya olarak saklanmaz. Görev durum geçmişi
  ayrı bir olay tablosudur. Her satır yalnızca ilgili geçişi ve zamanını
  saklar, görev adı ve sahibi `missions` tablosunda kalır.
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

PostgreSQL **16.16** üzerinde 9 tablo, **22 CHECK**, **11 yabancı anahtar**,
**9 birincil anahtar**, **5 UNIQUE kısıtı** ve **43 NOT NULL sütunu** sayıldı.
Ayrıca 6 görünüm, 2 prosedür, 3 fonksiyon, 2 kullanıcı tetikleyicisi ve
20 indeks doğrulandı. Üç fonksiyondan biri durum geçmişi tetikleyici
fonksiyonudur. [Katalog ve bütünlük testi çıktısı](validation/postgresql-design-9.txt)
