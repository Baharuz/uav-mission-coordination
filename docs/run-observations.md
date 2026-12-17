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
