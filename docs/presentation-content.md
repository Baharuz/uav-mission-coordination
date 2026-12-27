# Veritabanı dersi sunum içeriği

Bu metin dersin zorunlu sunum şablonuna aktarılmak üzere hazırlanmıştır.
Şablon dosyası henüz paylaşılmadığı için slayt düzeni ve görsel yerleşimi
tamamlanmamıştır. Proje bağlantısı her kopyada görünür olmalıdır:
**https://github.com/Baharuz/uav-mission-coordination**. Ekip Trello veya
başka bir herkese açık proje panosu kullanıyorsa onun bağlantısı da son
slayta eklenmelidir.

## 1. Proje: İHA Görev Koordinasyonu

**Slayt metni:** PostgreSQL destekli görev, filo ve telemetri yönetimi.
Vue ön yüzü, Node API geçidi ve ayrı gRPC telemetri gösterimi.
GitHub: https://github.com/Baharuz/uav-mission-coordination

**Anlatım:** Veritabanı sunumunda PostgreSQL (RDBMS) seçeneği ele alınır.
Diğer veritabanı seçenekleri bu uygulamanın kapsamına dahil değildir.

## 2. Veri akışı

**Slayt metni:** Kullanıcı → Vue paneli → API geçidi → Mission Service → PostgreSQL.
Panel filo, görev ve açık uyarıları veritabanı view'larından alır.
`/api/drones`, Telemetry Service üzerinden aynı PostgreSQL filosunu gRPC ile okur.

**Kanıt:** [`services/api-gateway/server.js`](../services/api-gateway/server.js),
[`frontend/src/App.vue`](../frontend/src/App.vue).

## 3. Dokuz tablo ve ER modeli

**Slayt metni:** `roles`, `users`, `drones`, `missions`,
`mission_assignments`, `waypoints`, `telemetry`, `alerts`, `mission_status_history`.
Görev–İHA ilişkisi atama tablosuyla, rota ise sıralı noktalarla kurulur.

**Görsel:** [`database-design.md`](database-design.md) içindeki Mermaid ER
diyagramını şablona yerleştirin.

## 4. Normalizasyon ve bütünlük

**Slayt metni:** Rol adı `users` içinde tekrarlanmaz; çoktan çoğa atama
ayrı tablodadır; görev özeti view ile hesaplanır. PostgreSQL 16.16 kontrolünde
22 `CHECK`, 11 yabancı anahtar, 43 `NOT NULL` sütunu, 9 birincil anahtar ve
5 benzersizlik kısıtı görüldü.

**Kanıt:** [`database-design.md`](database-design.md),
[`006_design_checks.sql`](../database/006_design_checks.sql).
Canlı demoda geçersiz batarya ve yinelenen seri numarasının reddedildiğini
gösterin.

## 5. View'lar

**Slayt metni:** Filo durumu, aktif görevler, son telemetri, görev özeti,
açık uyarılar ve maskeli kullanıcılar için **6 view**.

**Kanıt:** [`002_logic.sql`](../database/002_logic.sql).
`SELECT * FROM v_mission_summary;` ve `SELECT * FROM v_users_masked;`
sorgularını çalıştırın.

## 6. Procedure ve fonksiyonlar

**Slayt metni:** `assign_drone` atamadan önce İHA uygunluğunu ve operatör
rolünü doğrular; `complete_mission` görevi tamamlar. `drone_is_available`
ve `mission_duration_minutes` iş fonksiyonlarıdır. Üçüncü fonksiyon, iki
tetikleyici üzerinden görev geçmişine başlangıç ve geçiş kayıtlarını yazar.

**Kanıt:** [`002_logic.sql`](../database/002_logic.sql).
`006_design_checks.sql` nesne sayılarını da raporlar.

## 7. Yetki ve maskeleme

**Slayt metni:** API'de izleyici, operatör ve yönetici anahtarları ayrıdır.
İzleyici okur, operatör görev işlemlerine erişir, yönetici maskeli kullanıcı
listesini görür. PostgreSQL'de `uav_app` ve `uav_viewer` rolleri için ayrı
izinler tanımlanır.

**Kanıt:** [`004_permissions.sql`](../database/004_permissions.sql),
[`server.js`](../services/api-gateway/server.js).
Bu prototip paylaşılan rol anahtarları kullanır; bireysel oturum ve denetim
kaydı bulunduğu iddia edilmemelidir.

## 8. Sorgu performansı

**Slayt metni:** 100.000 telemetri satırlık tek ölçümde son 20 kayıt
indeksle **0,018 ms**, indeks taraması karşılaştırma için kapatıldığında
**3,975 ms** sürdü. Açık uyarı sorgusu kısmi indeksi kullandı.

**Kanıt:** [`performance-results.md`](../database/performance-results.md),
[`005_performance_demo.sql`](../database/005_performance_demo.sql).
Bu sürelerin tek çalıştırmaya ait olduğunu ve donanım/önbelleğe göre
değişebileceğini slaytta belirtin.

## 9. Ön yüz ve canlı kullanım

**Slayt metni:** Panel aktif görev, görevdeki İHA, filo ve uyarı sayılarını
gösterir; görev listesi ve filo tablosu gerçek PostgreSQL sorgularından
beslenir. Mobil görünüm desteklenir.

**Görsel:** Çalışan panelin masaüstü ve mobil ekran görüntüleri.
**Canlı adımlar:** [`demo-runbook.md`](demo-runbook.md).

## 10. Sonuç ve bağlantılar

**Slayt metni:** PostgreSQL seçeneğinde 9 tablo, 5 kısıt türü, 6 görünüm,
2 prosedür, 3 fonksiyon, 2 tetikleyici, yetkilendirme, maskeleme ve ön yüz gösterildi.
GitHub: **https://github.com/Baharuz/uav-mission-coordination**

**Anlatım:** Ekip ayrıca Trello gibi bir pano kullanıyorsa yalnızca gerçek,
herkese açık bağlantısını ekleyin. Soru-cevap için veritabanı SQL dosyaları
ve ER diyagramı hazır tutulmalıdır.
