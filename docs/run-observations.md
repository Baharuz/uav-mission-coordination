# Koşu ölçümleri ve devir geçmişi

`013_run_observations.sql` dosyasını 011 uygulanmış veritabanına uygula.
Koşu kimliği, telemetri ve görev atamalarında kullanılan mevcut görev kimliğidir.

- `GET /api/fleet` üç aracın NED konumunu, ölçüm zamanını ve yatay belirsizliğini sunar.
- `GET /api/missions/:id/observations` atanan araçların koşuya ait son ölçümlerini ve son 200 devir kaydını döndürür. Her araç için eksik konum, konum geçersizliği, eski konum, eksik belirsizlik ve eksik batarya ayrı işaretlenir.
- `POST /api/missions/:id/handoffs` operatör veya yönetici yetkisiyle sonuçlanmış bir devir denemesini kaydeder. Kabul edilen sonuç için UTC kabul ve yetki bitiş zamanı, başarısız sonuç için hata nedeni gerekir. Sürüm, koşu içindeki devir denemesini tanımlar ve tekrar kullanılırsa HTTP 409 döner. İki araç da koşuya atanmış olmalıdır.

Kayıt sırasında eski ve yeni sahip, sürüm, sonuç, kabul zamanı, yetki
bitişi, yöntem, karar gerekçesi ve hata nedeni PostgreSQL'e yazılır.
Aynı SQL ifadesi koşuya atanmış araçların son ölçüm anlık görüntülerini
de saklar. Konum ve belirsizlik için ayrı alım zamanları tutulur. Geçmiş
kayıt daha sonra gelen telemetriyle değişmez. Uç nokta devir sonucunu
denetim amacıyla kaydeder. Görev yürütücüsü veya deney denetleyicisi
sonucu çağrıyla bildirir.

Belirsizlik, PX4 `ODOMETRY` poz kovaryansının yatay köşegeninden
`sqrt(var_n + var_e)` ile metre cinsinden hesaplanır. Pozisyon ile
odometri mesajlarının okuyucuya gelişleri arasında en fazla bir saniye
olmalıdır. Geçerli kovaryans olmadığında alan boş kalır. Bu değer EKF'nin
yaşanan hataya dair kestirimidir. [PX4 VehicleOdometry mesajı](https://docs.px4.io/main/en/msg_docs/VehicleOdometry)

## Doğrulama

İzole PostgreSQL 16 veritabanında 013 migration'ı iki kez uygulandı.
Üç PX4 SITL aracı yerdeyken geçerli NED konumu, zaman damgası ve yatay
belirsizlik PostgreSQL, `/api/fleet` ve ATLAS Filo sayfasında kontrol edildi.
Bir örnekte belirsizlik değerleri UAV-001 için 0,164 m, UAV-002 için
0,164 m ve UAV-003 için 0,139 m idi.

İzole testte API'ye bir kabul ve bir zaman aşımı sonucu gönderildi. Her
kayıt üç araçlık ölçüm görüntüsünü sakladı. ATLAS Görevler sayfasında
kabul edilen ve başarısız kayıtlar ayrı bölümlerde göründü. İzleyiciyle
yazma isteği 403, aynı sürümle ikinci yazma 409 döndü. Ölçümsüz bir
koşuda atanan üç aracın her biri eksik konum, belirsizlik ve batarya
işaretleriyle döndü.

## Karar geçmişi SQL sorgusu

[Karar geçmişi sorgusu](../database/examples/iha-karar-gecmisi.sql)
her devir sonucu için karar anındaki araç görüntüsünü bir satıra açar.
Karar zamanı, ölçüm zamanı, NED koordinatları, çerçeve, belirsizlik ve
alım zamanı, pil, yöntem, gerekçe, sonuç ve eksik ölçüm işaretleri
aynı sonuç kümesindedir.

20 Aralık 2026 kontrolünde açık `atlas_demo_local_1fb563f` veritabanında
sorgu başarılıydı ve devir tablosu boştu. Şema gerekli alanları içeriyordu.
17 Aralık kabul testinin izole `atlas_obs` veritabanında aynı sorgu iki
deneme için üçer araç satırı döndürdü. Eksik ölçüm işaretleri üçüncü bir
geçici denemeyle doğrulandı, işlem geri alındı.

- [İki kabul testi denemesinin CSV çıktısı](validation/px4-decision-history-query.csv)
- [Eksik ölçüm testi](validation/px4-decision-history-missing.txt)

## Devir onayı

`015_handoff_approval.sql` ile `mission_handoff_history.approved_at`
eklenir. `POST /api/missions/:id/handoffs` kabul sonucu kaydedilirken
isteğe bağlı `approvedAt` UTC zamanını alır. Onay zamanı kabul
zamanından önce veya yetki sonuna eşit ya da sonra olamaz.
Başarısız sonuca onay zamanı gönderilemez. Önceki kayıtlar ve onay
verilmeyen kabul kayıtları `approved_at = NULL` ile korunur.
API `approval_status` alanını `approved`, `unapproved` veya
`failed` olarak döndürür.

ATLAS Görevler sayfasında seçili koşu için onaylanan, onaysız ve
başarısız devirler üç ayrı bölümde görünür. Kayıt, kabul, onay, yetki
süresi (kabulden yetki bitişine kadar), bitiş zamanı ve hata nedeni
gösterilir. Bu alanlar denetim kaydıdır ve tek başına uçuş yetkisi
oluşturmaz.

20 Aralık 2026 tarihinde açık yerel şemaya ve izole
`atlas_energy_partial` test veritabanına migration uygulandı.
İzole koşuda üç örnek POST kaydı oluştu ve PostgreSQL, GET yanıtı
ve panel alanları birebir doğrulandı. Kabul öncesindeki onay ve
başarısız kayıtla gönderilen onay HTTP 400 ile reddedildi.

- [Karşılaştırma çıktısı](validation/handoff-approval-comparison.csv)
- [ATLAS ekran görüntüsü](validation/handoff-approval-panel.png)
