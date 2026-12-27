# Deney başlangıcını sıfırlama, kesme ve devam testi

İzole `atlas_reset_resume` PostgreSQL veritabanında
`open-easy-101` eşleştirilmiş grubunun başlangıç/sıfırlama
kontrolü yürütüldü. Betik yalnızca başlangıç durumunu doğrular.
Bilimsel uçuş deneyinin sonuç kaydı başka bir aşamadır.

Her başlangıçta önceki açık test görevleri PostgreSQL'de iptal
edilir. Her deneme ayrı Gazebo bölümü ve ayrı PX4 çalışma dizinleri
oluşturur. Gazebo'ya `--seed 101` ile tohum verilir.
Üç aracın başlangıç NED konumu Gazebo referansından, pil yüzdesi
MAVLink'ten alınır. Araç kimliği, disarm durumu ve GNSS/EV
parametreleri de doğrulanır. Aynı tohum ile ilk altı rastgele örnek
karşılaştırılır. Bu kontrol tüm odometri/rüzgâr akışının
gerçek uçuş sırasında uygulanmasını kapsamaz.

Başlangıç konum toleransı 0,25 m, telemetri pil yüzdesi toleransı
1 yüzde puandır. Planlanan pil her araç için %100'dür.
Gözlenen yaklaşık 0,013 m D sapması modelin Gazebo'daki
başlangıç yer temasına ait bir ölçümdür.

Tamamlanmış başlangıç kontrolü, koşu kimliğiyle atomik olarak
yayımlanan ayrı JSON dosyasına kaydedilir. Yeniden başlatıldığında
dosya ile manifest karşılaştırılır. Mevcut kayıt atlanır,
tamamlanmamış koşu yeni bir görev ve yeni bir dünya ile tekrar
başlatılır. Test kayıtları bilimsel deney matrisindeki `planned`
durumuna dokunmaz.

## Komutlar

İzole veritabanına 001–004 ve 007 migration'larını uygula.
ROS Jazzy ortamını yükle, mevcut PX4 paket dizinini ve
`atlas_reset_resume` bağlantısını tanımla.

```bash
source /opt/ros/jazzy/setup.bash
python3 simulation/experiments/verify_reset_resume.py \
  --manifest simulation/experiments/run-matrix.csv \
  --group open-easy-101 --state-dir /tmp/atlas-reset-test \
  --px4-package "$PX4_PACKAGE" --interrupt-at Y2
python3 simulation/experiments/verify_reset_resume.py \
  --manifest simulation/experiments/run-matrix.csv \
  --group open-easy-101 --state-dir /tmp/atlas-reset-test \
  --px4-package "$PX4_PACKAGE"
```

Birinci komutun kontrollü kesme çıkış kodu 130'dur. İkinci
komutun tamamlanan Y1'i atlaması ve yarım kalan Y2'den devam
etmesi beklenir. Test için PX4 örnekleri 6–8 ve dinleme portları
14546–14548 kullanılır.

## Sonuç

Y1 başlangıç kontrolü tamamlandı. Y2 başlangıcından sonra kontrollü
kesme yapıldı (çıkış kodu 130). Devamda Y1 atlandı, yarım kalan
Y2'nin aktif PostgreSQL görevi iptal edildi ve Y2 yeni bir
Gazebo bölümüyle tekrar başlatıldı. Ardından Y3 ve Y4 başlangıç
kontrolleri de tamamlandı. Dört tamamlanmış kayıt dört ayrı
Gazebo bölümünden üretildi.

| Kontrol | Sonuç |
|---|---|
| Tamamlanan başlangıç kontrolü | 4/4 (Y1–Y4) |
| Tohum ve rastgele örnek dizisi | Aynı |
| Eşleştirilmiş araç konum farkı | En fazla 0,000001001 m |
| Eşleştirilmiş pil farkı | En fazla 1 yüzde puan |
| Y1 ve Y2 tamamlanmış dosyalar | SHA-256 özeti aynı |
| Yarım kalan görev | İptal edildi ve yeni görevle tekrar başlatıldı |

MAVLink pil ölçümü başlangıçta %99–100 arasında geldi ve
planlanan %100 değerden en fazla bir yüzde puan saptı.
Başlangıçta Gazebo keşif zaman aşımı ve sonradan karşılaştırmada
JSON liste/Python tuple tür uyuşmazlığı gözlendi. Keşif süresi
artırıldı, parametre kontrolü beklenen anahtarları kullanacak
şekilde düzenlendi, karşılaştırma türleri normalize edildi.
Devam sırasında görülen bir glibc uyarısına rağmen test çıktıları
alındı ve tamamlanan kayıtların özetleri doğrulandı.

- [Başlatma, kesme ve devam konsol kaydı](experiment-reset-resume.txt)
- [Başlangıç değerlerinin karşılaştırması](experiment-reset-initial-state.csv)
- [PostgreSQL görev durumları](experiment-reset-mission-history.csv)
