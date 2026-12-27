# RabbitMQ telemetri demosu

Bu işçi, ana ATLAS Camel hattına ek olarak kullanılan bağımsız bir demodur.
PX4 okuyucuları mevcut `telemetry` tablosuna doğrudan yazar. Bu örnek, aynı
tablo için bağımsız bir RabbitMQ giriş yolu ekler. Olayın `serial_number`
alanı `drones.serial_number` ile eşleşir. Dronun o anki durumunu değiştirmez.

## Windows PowerShell ve Docker Desktop

Docker Desktop'ı Linux containers modunda açın. Bu klasörde:

```powershell
Copy-Item .env.example .env
# .env içinde iki yerel demo parolasını değiştirin.
docker compose up -d --build
docker compose run --rm tools python telemetry_queue.py publish --serial UAV-001 --altitude 12.5 --battery 78
docker compose logs consumer
docker compose --profile tools run --rm tools
```

Son komut üç otomatik doğrulama yapar. Demo kendi PostgreSQL veritabanını ve
RabbitMQ broker'ını başlatır. Başlangıç SQL'i yeni veritabanı hacmine uygulanır.
RabbitMQ yönetim ekranı http://localhost:15672 adresindedir. Mevcut broker
kullanılıyorsa `RABBITMQ_VHOST` ile ayrılmış bir sanal sunucu seçilebilir.

Mevcut PostgreSQL'i kullanmak için `database/009_telemetry_event_id.sql`
migrasyonunu bir kez uygulayın. Süreç `DATABASE_URL` üzerinden mevcut
`uav_app` rolüyle bağlanabilir. Docker demo veritabanı yalnızca örnek veri
içerir ve kendi kullanıcı hesabını kullanır.

## Olay ve doğrulama

- Sürüm 1 olayında UUID `event_id`, araç seri numarası, saat dilimli
  `recorded_at`, irtifa ve batarya vardır. Enlem ve boylam isteğe bağlıdır.
- Üretici kalıcı mesajı bir quorum kuyruğuna gönderir ve broker onayını bekler.
  Tüketici `INSERT` işlemi commit edildikten sonra manuel ACK verir.
- Geçici veritabanı hatasında `NACK(requeue=true)` gönderilir. Yeniden
  teslim sayısı RabbitMQ'dan alınır. Üç yeniden deneme hakkı tükenirse veya
  olay geçersizse mesaj `uav.telemetry.v1.dead` kuyruğuna yönlendirilir.
- PostgreSQL benzersiz UUID kısıtı ve `ON CONFLICT DO NOTHING` aynı olayın
  ikinci satırı oluşturmasını engeller. Önceki doğrudan yazarlar UUID
  vermeden çalışabilir. Bir olay yeniden yayımlanırken UUID korunmalıdır.
- `verify.py` bağımsız bir test kuyruğu açar, geçici PostgreSQL kilidiyle
  SQLSTATE `55P03` üretir, yeniden teslimi ve satır sayılarını doğrular.
  İzole demo veritabanında iki doğrulama olayı saklanır.

[RabbitMQ ACK ve publisher confirms](https://www.rabbitmq.com/docs/confirms)
