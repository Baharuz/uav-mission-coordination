# Veritabanı tasarımı

## Hangi şema kullanılıyor?

| Kurulum | Tablolar | SQL dosyalarının uygulama sırası |
| --- | ---: | --- |
| Ders teslimi (`delivery`) | 9 | 001–004, 007–009 |
| ATLAS paneli (`atlas`) | 10 | Ders teslimi + 011, 013, 015 |
| Panel ve hücre planı (`grid`) | 12 | ATLAS + 010, 012 |
| ATLAS ve SITL (`sitl`) | 16 | 001–004, 007–016, numara sırasıyla |

005 performans deneyi, 006 bütünlük testidir. Kurulum sırasında ikisini de atlayın.
004 öncesinde `uav_app` ve `uav_viewer` rollerini oluşturun. Panel kuruluysa
SITL için eksik 010, 012, 014 ve 016 dosyalarını sırayla uygulayın.
[Doğrulama kaydı](validation/postgresql-profiles.txt) her kurulum için ayrı ölçüm içerir.

## Ortak çekirdek · 9 tablo

İlk sekiz tabloyu 001, durum geçmişini 007 oluşturur. 008 bağlantı bilgilerini,
009 ise yinelenen telemetri mesajlarını ayırt etmek için isteğe bağlı olay kimliğini ekler.

Diyagram güncel sütunları gösterir. Ders tesliminde aşağıda belirtilen 011 ve 013
telemetri alanları bulunmaz. `altitude_m` bu sürümde zorunludur.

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
      double north_m
      double east_m
      double down_m
      text coordinate_frame
      text frame_id
      timestamptz measurement_timestamp
      boolean position_valid
      smallint mav_system_id
      text mission_frame_id
      double mission_north_m
      double mission_east_m
      double mission_down_m
      double horizontal_uncertainty_m
      timestamptz uncertainty_received_at
      text uncertainty_source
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

## ATLAS ve SITL ilişkileri · 7 ek tablo

Bu diyagramda `missions`, `drones` ve `mission_assignments` ilk diyagramdaki
tablolardır. ATLAS yalnızca görev devri geçmişini ekler. Altı `sitl_` tablosu
simülasyon kurulumuna aittir. Sunumdaki `grid` profili bunlardan yalnızca
`sitl_mission_runs` ve `sitl_mission_cells` tablolarını kullanır. Diyagramlar birlikte 16 tabloyu ve 21 yabancı
anahtar ilişkisini gösterir.

```mermaid
erDiagram
    missions ||--o{ mission_handoff_history : kaydeder
    drones ||--o{ mission_handoff_history : previous_owner
    drones ||--o{ mission_handoff_history : new_owner
    mission_assignments ||--o| sitl_mission_runs : ucus
    sitl_mission_runs ||--o{ sitl_mission_cells : plan
    sitl_mission_cells ||--o| sitl_cell_authority : yetki
    sitl_mission_runs ||--o{ sitl_cell_authority : owner_id
    sitl_cell_authority ||--o{ sitl_cell_authority_events : olay
    missions ||--o| sitl_common_return_event : donus_komutu
    sitl_mission_runs ||--o| sitl_return_outcomes : sonuc

    mission_handoff_history {
      bigint mission_id PK,FK
      int version PK
      bigint previous_owner FK
      bigint new_owner FK
      timestamptz recorded_at
      timestamptz accepted_at
      timestamptz lease_expires_at
      timestamptz approved_at
      text outcome
      text error_reason
      text method
      text decision_reason
      jsonb observations
    }
    sitl_mission_runs {
      bigint mission_id PK,FK
      bigint drone_id PK,FK
      int altitude_m
      text state
      timestamptz updated_at
      text mission_frame_id
    }
    sitl_mission_cells {
      bigint mission_id PK,FK
      int cell_row PK
      int cell_column PK
      bigint drone_id FK
      int visit_order
      numeric north_m
      numeric east_m
      numeric latitude
      numeric longitude
      timestamptz visited_at
    }
    sitl_cell_authority {
      bigint mission_id PK,FK
      int cell_row PK,FK
      int cell_column PK,FK
      bigint owner_id FK
      int version
      timestamptz accepted_at
      timestamptz lease_expires_at
      timestamptz released_at
    }
    sitl_cell_authority_events {
      bigint id PK
      bigint mission_id FK
      int cell_row FK
      int cell_column FK
      text action
      bigint requested_owner
      int expected_version
      bigint previous_owner
      int previous_version
      bigint resulting_owner
      int resulting_version
      timestamptz recorded_at
      timestamptz lease_expires_at
      text outcome
      text reason
    }
    sitl_common_return_event {
      bigint mission_id PK,FK
      timestamptz issued_at
      text reason
    }
    sitl_return_outcomes {
      bigint mission_id PK,FK
      bigint drone_id PK,FK
      text classification
      timestamptz return_started_at
      timestamptz landed_at
      double remaining_battery_pct
      timestamptz battery_received_at
      timestamptz recorded_at
      text error_reason
    }
```

Birleşik yabancı anahtarlar birden fazla sütunu **birlikte** doğrular. Uçuş,
hücre ve iniş sonucu aynı görevdeki araçla eşleşir. Hücreyi tanımlayan üçlü
`(mission_id, cell_row, cell_column)` yetki ve olay tablolarını bağlar.
Yetki sahibi ayrıca `(mission_id, owner_id)` ile uçuşa bağlanır. Olaydaki
talep edilen araç kimliği, ataması olmayan bir adayın reddini de kaydedebilmek
için bağımsız bir FK taşımaz. Ortak komut oluşmadan erken dönüş mümkün
olduğundan sonuç doğrudan uçuşa bağlıdır.

### Yeni sütunlar

- **011 ve 013 · `telemetry`** — Yerel NED konumu (`north_m`, `east_m`, `down_m`),
  `coordinate_frame`, `frame_id`, `measurement_timestamp`, `position_valid` ve
  `mav_system_id` aynı ölçüme aittir. Ortak görev konumu `mission_frame_id`,
  `mission_north_m`, `mission_east_m`, `mission_down_m` ile tanımlanır.
  `horizontal_uncertainty_m`, `uncertainty_received_at` ve `uncertainty_source`
  kestiricinin bildirdiği belirsizliği saklar. Gerçek hata deneyde referans konumdan hesaplanır.
  Yerel ölçümlerde `altitude_m` boş olabilir.
- **012 ve 015** — Uçuşun görev çerçevesi `mission_frame_id` ile belirtilir.
  Hücre enlemi ve boylamı yerel rotalarda boş kalabilir. Devirde `approved_at`
  yalnızca kabulden itibaren ve yetki süresi dolmadan verilebilir. Kabul edilmiş
  bir kayıt onay beklerken bu alan boş kalır.

## Normalizasyon kararı

- **1NF:** Her alan tek bir değer taşır. Bir görevin rota noktaları ayrı
  `waypoints` satırlarıdır. İHA ve operatör listeleri bir metin alanında tutulmaz.
- **2NF:** Çoktan çoğa görev–İHA ilişkisi `mission_assignments` üzerinden
  çözülür. Birleşik anahtar `(mission_id, drone_id)` tekrar atamayı engeller;
  `operator_id` bütün atamaya aittir.
- **3NF:** Rol adı `users` içinde tekrarlanmaz. Kullanıcı `roles` tablosuna bağlanır.
  İHA modeli, seri numarası ve güncel durumu `drones` tablosunda; görev adı ve
  yaşam döngüsü `missions` tablosunda tutulur. View'lardaki araç sayısı ve
  görev süresi hesaplanır, kalıcı kopya olarak saklanmaz. Görev durum geçmişi
  ayrı bir olay tablosudur. Her satır yalnızca ilgili geçişi ve zamanını
  saklar, görev adı ve sahibi `missions` tablosunda kalır.
- `telemetry.battery_percent` geçmişte ölçülen değerdir;
  `drones.battery_percent` güncel işletim değeridir. Bu iki alan farklı zamanı
  temsil ettiği için bilinçli olarak ayrı tutulur.

### Yedi ek tablo neden ayrı tutuluyor?

**1NF** için her satırın hangi tek olayı veya durumu temsil ettiği belirlenir.
**2NF** için birleşik anahtarın yalnızca bir kısmıyla belirlenebilen bilgiler
ayrılır. **3NF** için araç modeli, görev adı ve kullanıcı bilgileri kendi
tablolarından okunur. Aşağıdaki kararlar anahtarları ve iş kurallarını açıklar.

| Tablo ve anahtar | Neden ayrı? | Örnek ve bütünlük kuralı |
| --- | --- | --- |
| `mission_handoff_history` · görev + sürüm | Aynı görevde her devir denemesi ayrı bir karardır. Yöntem, gerekçe, ölçümler ve zamanlar bu denemeye bağlıdır. | Sürüm 1 zaman aşımına uğrarsa sürüm 2’nin kabulü ilk hatayı korur. Eski ve yeni araç farklı olmalıdır. |
| `sitl_mission_runs` · görev + araç | Bir görevde her aracın uçuş yüksekliği ve durumu farklı olabilir. Aynı araç ileride başka bir göreve katılabilir. | Birleşik FK atamayı zorunlu kılar. Kısmi benzersiz indeks aynı aracın iki etkin uçuşa katılmasını engeller. |
| `sitl_mission_cells` · görev + satır + sütun | Hücrenin konumu ve ziyaret zamanı tüm hücre kimliğine bağlıdır. Araç bilgisi değişse de hücrenin kimliği korunur. | `(mission_id, drone_id, visit_order)` ikinci aday anahtardır. Aynı araçta aynı ziyaret sırası tekrarlanamaz. |
| `sitl_cell_authority` · görev + satır + sütun | Başlangıç planı ile süreli ziyaret yetkisi ayrı tutulur. Bir hücrenin güncel yetkisi en fazla bir satırdır. | Planlanan araç 1 iken yetki sürüm 2 ile araç 2’ye geçebilir. Yetki süresi, bırakma zamanı ve sürüm birlikte değerlendirilir. |
| `sitl_cell_authority_events` · olay kimliği | Aynı hücre ve sürüm için birden çok ret oluşabilir. Her isteği ayrı kaydetmek önceki kararların korunmasını sağlar. | Eski sürümle gelen istek `rejected / stale_version` olarak kaydedilir. Güncel yetki sahibi değişmez. |
| `sitl_common_return_event` · görev | Ortak dönüş emrinin zamanı ve gerekçesi göreve aittir. Araç başına kopyalanması güncelleme tutarsızlığı doğururdu. | Görev kimliği hem PK hem FK olduğu için görev başına en fazla bir ortak komut vardır. |
| `sitl_return_outcomes` · görev + araç | İniş zamanı, kalan pil, sınıflandırma ve hata her uçuşa özgüdür. | Aynı görevde bir araç erken, diğeri ortak komutla dönebilir. Pil değeri varsa 0–100 arasında olmalıdır. |

**Geçmiş ve normalizasyon sınırı.** `observations` bir karar anındaki ölçümleri
tek JSONB belgesi olarak korur. İçindeki alanlar tek tek yabancı anahtar veya
tip kısıtlarıyla denetlenmez. Olay satırlarındaki önceki ve sonraki sahipler
de olay anının kopyalarıdır. Bunları güncel yetkiyle değiştirirsek geçmiş
yeniden üretilemez. Bu nedenle geçmiş kayıtları için tüm JSON içeriğinin
3NF olduğu varsayılmıyor. Kalıcı araç özellikleri için kaynak `drones`,
güncel hücre yetkisi için kaynak `sitl_cell_authority` tablosudur.

**Örnek devir.** Testte (1,1,1) hücresinin ilk sahibi sürüm 1’i bıraktı.
İkinci araç sürüm 2’yi aldı. İlk sahibin sürüm 1 ile tekrarladığı bırakma
isteği reddedildi. Son durumda tek yetki satırı ve üç olay vardır.
[Örnek veri ve doğrulamalar](../database/examples/restore-extension-fixtures.sql).

## Bütünlük stratejisi

| Kısıt türü | Örnek |
| --- | --- |
| Birincil anahtar | `drones.id`, atamada `(mission_id, drone_id)`, hücrede üçlü anahtar |
| Yabancı anahtar | `mission_assignments.drone_id → drones.id` |
| Benzersizlik | `drones.serial_number`, `users.email`, `(mission_id, sequence_no)` |
| Zorunluluk | İHA adı, seri numarası, model, görev adı ve ilişkisel anahtarlar |
| CHECK | Batarya `0..100`, koordinat aralıkları, geçerli durumlar, tarih sırası |

`database/006_design_checks.sql` katalog sayımlarını ve geçersiz veri ekleme
denemelerini çalıştırır. İşlem sonunda `ROLLBACK` kullanır. Sorgu performansı
için indeksler ve tekrar üretilebilir planlar
[`performance-results.md`](../database/performance-results.md) içindedir.

## PostgreSQL katalog sonuçları

| Kurulum | PK | FK | CHECK | UNIQUE | NOT NULL | Görünüm | Prosedür | Fonksiyon | Tetikleyici | İndeks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Ders teslimi (9) | 9 | 11 | 22 | 5 | 43 | 6 | 2 | 3 | 2 | 20 |
| ATLAS (10) | 10 | 14 | 30 | 5 | 51 | 6 | 2 | 3 | 2 | 22 |
| Hücre planı (12) | 12 | 16 | 37 | 6 | 63 | 6 | 2 | 3 | 2 | 26 |
| SITL (16) | 16 | 21 | 45 | 6 | 92 | 6 | 2 | 5 | 2 | 30 |

Sayımda birleşik anahtar tek kısıttır. İndeks sayısına PK ve UNIQUE için
oluşturulan indeksler de girer. Örneğin 010’daki kısmi benzersiz indeks,
katalogda ayrı bir UNIQUE kısıtı olarak sayılmaz. Kullanıcı tetikleyicileri
sayılırken PostgreSQL’in dahili FK tetikleyicileri dışarıda tutulur.

**Mermaid gösterimi:** `double` PostgreSQL’deki `double precision` türünü belirtir.
`waypoints` için `(mission_id, sequence_no)`, hücreler için
`(mission_id, drone_id, visit_order)` birlikte benzersizdir. `telemetry.event_id`
boş olabilir. Aynı UUID ile ikinci bir kayıt eklenemez.

SITL’deki iki ek fonksiyon hücre yetkisini bırakır ve devralır. Altı görünüm,
`assign_drone` ve `complete_mission` prosedürleri ile görev durumu geçmişinin
iki tetikleyicisi dört kurulumda da vardır.

### İndeks, prosedür ve işlem örneği

Geri yüklenmiş ATLAS veritabanında 100.000 ek telemetri ve 20.000 ek uyarı
satırıyla ölçüm yapıldı. Son 20 kaydı getiren sorgu `telemetry_drone_time_idx`
ile 0,019 ms, indeks kullanımı kapatıldığında 4,815 ms sürdü. Açık uyarı
sorgusu `alerts_open_idx` indeksini kullandı. Süreler bu koşuya aittir.
[Performans deneyi](../database/005_performance_demo.sql) örnek satırları
`ROLLBACK` ile geri alır.

[İşlem örneğinde](../database/examples/iha-transaction-procedure-demo.sql)
`assign_drone` ile oluşturulan atama `COMMIT` sonrasında görünür. İkinci
işlemde görevin durumu güncellenir ve pil değeri %101 yapılmaya çalışılır.
PostgreSQL `23514` hatasını üretir. `ROLLBACK` hem durum değişikliğini hem
tetikleyicinin yazdığı geçmişi geri alır. Son işlemde `complete_mission` ile
görev tamamlanır. Başlangıç kaydıyla birlikte üç geçmiş satırı kalır.

## Yedekleme ve geri yükleme

[Doğrulama betiği](../scripts/verify-database-profiles.py) dört ayrı kaynak
oluşturur. Her birini `pg_dump -Fc` ile yedekleyip yeni, boş bir hedefe
`pg_restore --single-transaction --exit-on-error` ile yükler. Şema ve
yetkiler, her tablonun satır sayısı ve sıralanmış satırların SHA-256 özeti,
ayrıca dizilerin değeri ve kullanım durumu karşılaştırılır. Geri yüklenen
veritabanında işlem, prosedür, geçmiş ve indeks deneyleri tekrar çalıştırılır.

[Dört kurulumun PostgreSQL 16.16 çıktısı](validation/postgresql-profiles.txt)
· [İlk teslimin katalog kaydı](validation/postgresql-design-9.txt)
· [Çalıştırma komutları](../database/README.md#backup-and-restore-verification)
