# ATLAS doğrulama kayıtları

## Güncel PostgreSQL kontrolleri

[9, 10, 12 ve 16 tablonun ayrı test sonuçları](postgresql-profiles.txt) ·
[İlişkiler ve tablo gerekçeleri](../database-design.md) ·
[Kontrolü yeniden çalıştırma](../../database/README.md#backup-and-restore-verification)

PostgreSQL 16.16 üzerinde örnek verilerle her kurulumdan ayrı bir yedek alındı.
Boş hedeflerde şema, yetkiler, satır özetleri ve diziler eşleşti. SITL için
yetkinin bırakılması, kabulü ve eski sürümün reddi de geri yüklenen olaylardan
kontrol edildi. Satır özetleri yalnızca aynı koşudaki kaynak ve hedef için
karşılaştırılır. Örnek zamanlar her çalıştırmada değişir.

## Dokuz tabloluk ilk teslimin kayıtları

Doğrulama tarihi 10 Aralık 2026. Uygulama tabanı
`origin/fix/local-startup` üzerindeki `1fb563f` commit'idir. Ana teslim,
001–004 ve 007–009 dosyalarıyla oluşan **9 tabloluk şemayı** kullanır.
SITL grid migration'ı 010 isteğe bağlıdır.

| Kontrol | Kayıt |
| --- | --- |
| Ubuntu temiz derleme, iki SOAP WSDL ucu, SOAP hata senaryosu, REST/gRPC/RabbitMQ ve tarayıcı | [Ubuntu demo](ubuntu-atlas-demo.txt) |
| ER, normalizasyon ve bütünlük | [ER ve normalizasyon](../database-design.md), [PostgreSQL katalog çıktısı](postgresql-design-9.txt) |
| Şema ve satır eşitliği, tetikleyici ve uygulama yetkisi | [Yedekleme ve geri yükleme](postgresql-backup-restore-9.txt) |
| İndeks ve sıralı tarama, çalışma süresi ve tamponlar | [EXPLAIN ANALYZE çıktısı](postgresql-performance-9.txt) |
| Ayrı Apache jUDDI yayınlama, keşif ve keşfedilen SOAP çağrısı | [jUDDI/SOAP çıktısı](juddi-external.txt) |
| Migration tekrar uygulama, AMQP yeniden teslim ve SQL işlem örneği | [Uzlaştırma testleri](migration-reconciliation.txt) |
| Dal farkları, grid ve görev panosu | [Teslim kontrolü](../delivery-review.md) |
| Üç PX4 örneğiyle bağlantı kesme ve tekrar bağlanma | [Güncel PX4 filo çıktısı](px4-three-sitl-reconnect-5447991.txt), [önceki koşu](px4-three-sitl.txt) |
| İsteğe bağlı SITL grid kalkış, ziyaret, dönüş ve yeniden bağlantı | [Grid kabul çıktısı](px4-sitl-sweep.txt) |

Ubuntu uygulama koşusu mevcut ayrılmış PostgreSQL 19.0 örneğinde, CI ile
aynı temel migration listesiyle yürütüldü. 009 eklendikten sonra smoke testleri tekrar çalıştırıldı. Katalog, yedekleme ve performans
ölçümleri PostgreSQL 16.16 üzerinde aynı şemayla yapıldı. Yedeğin kaynak
ve hedef veritabanları ayrıydı. Ölçümlerde yalnızca örnek veri kullanıldı.

Üç araçlı GNSS'siz yerel rota doğrulaması için [kurulum ve test komutları](../px4-ekf2-odometry.md),
[konsol ve ULog özeti](px4-ekf2-odometry.txt) ve [ham ölçümler](px4-ekf2-odometry.csv).

Canlı NED telemetrisi için [çerçeve kaydı ve test komutları](../px4-ned-telemetry.md)
ile [üç araçlı PostgreSQL, API ve ATLAS kabul çıktısı](px4-ned-live.txt).

Ortak NED çerçevesinde üç araçla GNSS'siz tarama için [kurulum
ve komutlar](../px4-ned-grid.md) ve [uçuş, PostgreSQL, API, ATLAS ve PX4 ULog çıktısı](px4-ned-grid.txt).

Üç araç için aynı canlı ölçümün PostgreSQL, REST ve ATLAS arasındaki
[eşleştirme tablosu](px4-fleet-source-match.md) ve [ekran görüntüsü](px4-fleet-source-match.png).

Karar anı ölçümlerini devir sonuçlarıyla birleştiren [SQL sorgusu](../../database/examples/iha-karar-gecmisi.sql),
[önceki izole koşu çıktısı](px4-decision-history-query.csv) ve [eksik ölçüm doğrulaması](px4-decision-history-missing.txt).

Sabit %20 ve rota + belirsizlik yöntemleri için [çevrimdışı sınır testi](energy-decision-comparison.md)
ve [eşleştirilmiş karar kayıtları](energy-decision-comparison.csv).

Enerji nedeniyle erken dönüş ve iki devir koşulunda kalan hücreler için
[kabul kaydı](partial-grid-early-return.md), [kapalı koşul](partial-grid-closed.csv)
ve [açık koşul](partial-grid-open.csv).

Kalan hücre için [aday doğrulama senaryoları](handoff-candidates.md) ve
[seçim, gerekçe ve tahmini bitiş kayıtları](handoff-candidates.csv).

Bağlantı kaybı, gecikmiş kabul, eski sürüm ve çift aday için
[SITL hücre yetkisi testi](sitl-cell-authority.md) ve [kabul/ret kayıtları](sitl-cell-authority-events.csv).

Devir kabul/onay ayrımı için [POST, PostgreSQL, API ve ATLAS eşleştirmesi](handoff-approval-comparison.csv)
ve [panel ekran görüntüsü](handoff-approval-panel.png).

Ortak dönüş olayı ve üç aracın inişleri için [SITL kabul raporu](sitl-common-return.md),
[sonuç tablosu](sitl-common-return.csv) ve [uçuş kaydı](sitl-common-return.txt).

Deney başlangıcının sıfırlanması, tohum doğrulaması ve kesme/devam için
[doğrulama raporu](experiment-reset-resume.md), [başlangıç değerleri](experiment-reset-initial-state.csv)
ve [konsol kaydı](experiment-reset-resume.txt).

240 koşunun [çıktı denetimi ve geçerlilik kuralları](../experiment-output-audit.md),
[sentetik test çıktısı](experiment-audit-sample.txt), [örnek denetim tablosu](experiment-audit-sample.csv)
ve [başlangıç denetim tablosu](experiment-audit-current.csv).

21–22 Aralık canlı Y1–Y4 pilotları ve 240 koşuluk ana seri başlangıcı için
[doğrulama raporu](experiment-live-pilots.md), [pilot sonuç tablosu](experiment-live-pilot-outcomes.csv),
[ham ölçüm ve deneme arşivi](experiment-live-pilot-raw.tar.gz) ve [başlatma kaydı](experiment-study-launch.txt).

[Canlı ana deney sonuçları ve ham ölçümler](experiment-main/README.md) · [240 koşunun denetim tablosu](experiment-main/audit.csv).
