# Ana teslim son kontrolü

Bu kayıt 10 Aralık tarihindeki dal karşılaştırmasını içerir. Güncel panelde
10, SITL uzantılarıyla 16 tablo vardır. [Güncel şema ve ilişkiler](database-design.md)
ve [üç kurulumun geri yükleme testi](validation/postgresql-profiles.txt)
ayrı belgelenmiştir.

10 Aralık 2026 tarihinde GitHub dalları yeniden çekildi.
`fix/local-startup` için `1fb563f`, `main` için `54a54f7` karşılaştırıldı.
GitHub Actions üzerindeki **ATLAS demo verification** koşusu
`1fb563f` için başarılı sonuçlandı.

## Dal farkları

Sayılar solda `origin/fix/local-startup`, sağda ilgili dalın ortak
geçmişten sonraki commit sayısını gösterir. Kod eşdeğerliği içerik
karşılaştırmasıyla değerlendirildi.

| Karşılaştırılan dal | Sol / sağ | Teslim açısından fark |
| --- | --- | --- |
| `main` | 7 / 0 | Ana dal teslim dalının atası. Teslim kapsamı onaylandıktan sonra `fix/local-startup → main` PR'ı için temel hazır. |
| `gazebo-live-telemetry` | 7 / 4 | Üç PX4 okuyucusu ve SOAP istemcisi ana teslimde mevcut. Bu dal ayrıca doğrudan Gazebo yazıcısı, ayrı Python kuyruk servisi, `telemetry.event_id` tekilleştirme migration'ı ve SQL ders örnekleri içeriyor. |
| `feat/database-schema` | 14 / 10 | Eski migration düzeni ve bütünlük örnekleri var. Şema geçmişi farklı olduğundan ilgili örnekler gerekirse tek tek uyarlanmalı. |
| `feat/postgresql-telemetry` | 14 / 9 | Önceki PostgreSQL telemetri uygulaması var. Ana teslim aynı sorumluluğu repository ve ortak filo görünümleriyle yürütüyor. |
| `simulation/mission-handoff` | 14 / 1 | Düşük bataryada yedeğe görev devrini modelleyen bağımsız bir Python örneği var. Ana teslimde canlı devir özelliği doğrulanmadı. |

Migration çakışması çözüldü. 007 görev geçmişi, 008 PX4 bağlantı alanları
olarak kalır. 009, Gazebo dalının nullable `telemetry.event_id` UUID alanını
ve benzersizlik kısıtını ekler. Grid, isteğe bağlı 010'a taşındı. Ana teslim
001–004 ve 007–009 ile **9 tablo**, 010 ile **11 tablo** içerir.
Daha önce aynı grid tablolarını yerel 009 taslağıyla kurmuş veritabanında
010 tekrar uygulanabilir. Bir mevcut koşu ve hücreyle veri korunduğu
doğrulandı.

Ayrı Python AMQP işçisi, doğrudan Gazebo odometri yazıcısı, SQL ders
örnekleri ve düşük batarya görev devri simülasyonu teslim dalına alındı.
Mevcut Camel akışı ana demo olarak kalır. Python işçisi kendi kuyruk
sözleşmesinde tekrar teslim ve UUID tekilleştirmesi sağlar. Normal ACK,
gerçek PostgreSQL kilit hatasından sonra yeniden teslim ve aynı UUID'nin
yeni satır eklememesi canlı doğrulandı. Ayrı Gazebo sahnesi de PostgreSQL'e
ölçüm yazdı. [Uzlaştırma testleri](validation/migration-reconciliation.txt)

SITL grid koşusunun önceki canlı testi üç kalkış, altı hücre ziyareti,
üç iniş ve iniş sonrası tek araç kesintisiyle yeniden bağlantıyı
kapsıyor. Yürütücü zorla kapanırsa yarım kalan koşu otomatik olarak
yeniden devralınmıyor. Bu çalışma `fix/local-startup` dalında hazırlanmıştır.
`main` birleştirmesi ayrı kalır.

## README ve görev panosu

- [GitHub deposu](https://github.com/Baharuz/uav-mission-coordination) herkese açık istekte HTTP 200 döndürdü.
- [Görsel Doğrulama — Görev Takibi panosu](https://github.com/users/Baharuz/projects/4) herkese açık profilden bulundu ve doğrudan bağlantı HTTP 200 döndürdü. Açık pano verisinde 19 kart görüldü (9 Todo, 0 In Progress, 10 Done). Kartların tamamı `Baharuz/gorsel-dogrulama-ve-yas-tahmini` deposuna bağlı. Bu panoda görünür ATLAS kartı yok. Kartlar değiştirilmedi.
- README'deki mimari, ER, yerel çalıştırma ve doğrulama bağlantıları depo dosyalarına yönlendiriyor. Camel SOAP 8081 ile bağımsız Fleet SOAP 8082 ayrımı [yerel demo kılavuzunda](local-demo-checks.md) kayıtlı.
