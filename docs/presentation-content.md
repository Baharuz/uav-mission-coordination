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

## 3. Görevden hücreye ER modeli

**Slayt metni:** Dokuz temel tablo rol, kullanıcı, İHA, görev, atama, rota,
telemetri, uyarı ve durum geçmişini tutar. ATLAS onuncu tabloyla her devir
denemesini saklar. Sunumda hücre planlamasıyla 12 tablo vardır. Tam SITL kurulumu panelin on tablosuna altı tablo ekler. Bunlar uçuş, hücre, yetki,
yetki olayı, ortak dönüş komutu ve araç başına dönüş sonucudur.

**Görsel:** [İki ER diyagramını](database-design.md) art arda gösterin.
İlkinde görev ve İHA atamasını, ikincisinde bir hücrenin hangi araca
devredildiğini ve sonucun nasıl kaydedildiğini takip edin.

## 4. Normalizasyon ve bütünlük

**Slayt metni:** Rol adı `users` içinde tekrarlanmaz; çoktan çoğa atama
ayrı tablodadır; görev özeti view ile hesaplanır. PostgreSQL 16.16 kontrolünde
9 tabloluk sürümde 11, panelde 14, hücre planıyla 16, tam SITL kurulumunda 21 yabancı anahtar
doğrulandı. Hücre anahtarı görev, satır ve sütundan oluşur. Planlanan araç
ile hücrenin güncel yetkilisi ayrı tablolarda tutulur. Bir devirden sonra
eski sürümle gelen istek olay geçmişine ret olarak yazılır.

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
SITL'de yetki bırakma ve devralma fonksiyonlarıyla toplam beş fonksiyon vardır.
[İşlem örneği](../database/examples/iha-transaction-procedure-demo.sql) ile
başarılı atamayı ve geçersiz pil değeri yüzünden geri alınan işlemi gösterin.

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

**Slayt metni:** ATLAS’ın 10 tabloluk geri yüklenmiş örneğinde,
100.000 ek telemetri kaydıyla son 20 ölçüm indeksli sorguda **0,019 ms**,
sıralı taramada **4,815 ms** sürdü. Açık uyarılar için kısmi indeks kullanıldı.

**Ölçüm:** [ATLAS sorgu planı](validation/postgresql-profiles.txt).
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

## 10. Yedekleme ve sonuç

**Slayt metni:** Dört kurulumun her biri ayrı bir arşivden boş veritabanına
geri yüklendi. Şema, yetkiler, satır özetleri ve diziler eşleşti. Tam kurulumda
16 tablo, 16 PK, 21 FK, 6 görünüm, 2 prosedür, 5 fonksiyon, 2 tetikleyici ve
30 indeks doğrulandı.

**Canlı örnek:** [Test kaydının](validation/postgresql-profiles.txt) `[sitl]`
bölümünde üç yetki olayı ile iki dönüş sonucunu gösterin. Yedek geri
yüklendikten sonra `COMMIT`, `ROLLBACK` ve görev tamamlama kontrolleri de geçti.
[Deneyi tekrarlama](../database/README.md#backup-and-restore-verification).

GitHub: **https://github.com/Baharuz/uav-mission-coordination**

**Anlatım:** Ekip ayrıca Trello gibi bir pano kullanıyorsa yalnızca gerçek,
herkese açık bağlantısını ekleyin. Soru-cevap için veritabanı SQL dosyaları
ve ER diyagramı hazır tutulmalıdır.
