# Ana teslim doğrulama kayıtları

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
| VIO pilotu, OpenVINS ve Gazebo gerçeği karşılaştırması | [VIO pilot kaydı](vio-pilot-2026-12-19.md), [örnek hatalar](vio-pilot-2026-12-19.csv) |
| Karar servisi devir mantığı (3.1, 4.1–4.3) | [Karar servisi kaydı](decision-service-2026-12-19.txt), [JSON](decision-service-2026-12-19.json) |
| Enerji, rota belirsizliği ve ortak dönüş (3.3–3.5) | [Ölçüm kaydı](mission-tasks-2026-12-19.txt), [JSON](mission-tasks-2026-12-19.json), [CSV](mission-tasks-2026-12-19.csv) |
| İki araçlı devir senaryoları (4.5) | [Senaryo kaydı](verify-2of3-2026-12-19.json) |
| Aynı başlangıçla dört uçuş, parametre dosyası (5.1, 5.2, 5.4) | [Kampanya özeti](pilot-campaign-2026-12-19.txt), [JSON](pilot-campaign-2026-12-19.json), [parametreler](pilot-params-2026-12-19.json) |
| Stres ve kötüye kullanım kontrolleri (6.2) | [Stres kaydı](stress-2026-12-19.json) |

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

Kamera/IMU ile beslenen OpenVINS koşusu ve doğruluk ölçümü için [VIO pilot
kaydı](vio-pilot-2026-12-19.md); karşılaştırma betiği
`simulation/vio/analyze-flight.py`.

Tamamlanan on beş görevin özeti ve kanıt dizini için [görev kaydı](mission-tasks-2026-12-19.md).
