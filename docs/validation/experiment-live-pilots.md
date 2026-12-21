# Canlı Y1–Y4 pilotları ve ana deney başlangıcı

20–22 Aralık 2026. Açık, kolay, tohum 101 grubu kullanıldı. Her koşu
Gazebo'nun yeni bir dünyasında üç PX4 örneği ile GNSS füzyonu kapalı olarak
çalıştırıldı. Başarılı pilotlar ana 240 koşudan ayrı tutuldu.

| Yapılandırma | Geçerli deneme | Ziyaret edilen hücre | Süre (sim. s) | Ölçüm satırı | Güvenli iniş |
|---|---:|---:|---:|---:|---:|
| Y1 | 1 | 16/16 | 176,684 | 993 | 3/3 |
| Y2 | 1 | 16/16 | 177,688 | 995 | 3/3 |
| Y3 | 2 | 16/16 | 176,896 | 993 | 3/3 |
| Y4 | 1 | 16/16 | 176,972 | 994 | 3/3 |

- Dört pilotta 390'ar enerji kararı kaydedildi. Y1–Y2 %20 eşiğini,
  Y3–Y4 rota maliyeti ve belirsizlik payına göre hesaplanan eşiği kullandı.
- UAV-002 bağlantı kesintisi ve geri gelmesi 60/70 saniyede, 0,05 s
  olay toleransı içinde gerçekleşti. Tüm pilotlar 180 s öncesinde
  döndüğü için ortak dönüş olayı `not_reached` olarak kaydedildi.
- Kolay pilotlarda enerji nedeniyle ayrılma ve devir gereksinimi oluşmadı.
  Dinamik devrin gerçek enerji koşullarında görülmesi ana seride ölçülecektir.
- PX4'ün disarm sonrasında pil değerini yükseltebildiği Y3'ün son
  UAV-002 ölçümünde görüldü (%67 model, %79 PX4). Ham ölçüm korunmuştur;
  bilimsel enerji kararı ve kalan pil için manifestte tanımlanan tüketim
  modeli kullanılır. Önceki aktif ölçümler ile son örnek farkları CSV'de ayrı sütunlardır.
- Y3'ün ilk denemesi sonuç yayımlanmadan teknik olarak kesildi.
  Boş ölçüm dosyası ve kurtarılan teknik kesinti kaydı arşivde tutuldu;
  ikinci deneme aynı koşu kimliğine bağlandı.
- Çıktı denetimi beş dosyada dört geçerli bilimsel sonuç, sıfır denetim
  hatası ve pilot grubunun dışındaki 236 beklenen satır bildirdi. Ayrı
  canlı pilot doğrulayıcısı dört koşunun gerçek ölçümlerini kabul etti.
- Engelli dünya ön kontrolünde dört fiziksel engel Gazebo'da yüklendi,
  304 rota geometrik olarak doğrulandı. Rüzgâr komutları 2, 4, 1 m/s
  için Gazebo'nun `/world/default/wind_info` servisiyle eşleştirildi.

## Sürüm ve ham kayıtlar

Pilotlar yerel `f6ca3189e804aa82d39a0d96ad078e1d6e4489eb` commit'i ile
çalıştırıldı. Aynı kaynak ağacı SHA'sı
`d31510ac92731fda9233e933c39987ea3a3a7a44` olan GitHub kod commit'i
`420b67f290fd3d02313cc7f3fcf6d2ad945cd6cb` olarak yayımlandı.
Deney kayıtlarındaki özgün sürüm alanı ve ham dosya özetleri korunmuştur.

```bash
mkdir -p /tmp/atlas-live-pilot-audit
tar -xzf docs/validation/experiment-live-pilot-raw.tar.gz -C /tmp/atlas-live-pilot-audit
python3 simulation/experiments/verify_live_pilots.py \
  --results-dir /tmp/atlas-live-pilot-audit/results \
  --work-dir /tmp/atlas-live-pilot-audit/work \
  --version f6ca3189e804aa82d39a0d96ad078e1d6e4489eb
```

[Ham arşiv](experiment-live-pilot-raw.tar.gz) beş deneme JSON'u ve
ölçüm CSV'lerini içerir. [Deneme tablosu](experiment-live-pilot-outcomes.csv)
ölçüm ve sonuç dosyalarının SHA-256 özetlerini, [denetim CSV](experiment-live-pilot-audit.csv)
240 plan satırının eşleşmesini, [JSON](experiment-live-pilot-audit.json)
ise teknik denemeleri içerir. [Canlı kontrol çıktısı](experiment-live-pilot-summary.txt)
ve [dünya ön kontrolü](experiment-world-preflight.txt) ayrıca saklanmıştır.

## 240 koşu ana seri

Dört pilot kabul edildikten sonra `run_study.py` ile ana seri başlatıldı.
Yürütücü 240 bekleyen satırı bildirdi ve `open-easy-101-Y1` için üç aracın
Offboard ve arm komutlarını onayladı. İlk canlı NED ölçümleri çalışma
klasörüne yazıldı. Ana serinin sonuçları pilot sonuçlarından bağımsızdır.
[Başlatma doğrulaması](experiment-study-launch.txt) ilk koşunun çalıştığını
gösterir. Bu kayıt ana serinin tamamlandığı anlamına gelmez.

Çıktı ve günlük çalışma dizini `runtime/experiment-study-f6ca318` altında
saklanır. Kesinti halinde aynı sonuç ve çalışma dizinleriyle `run_study.py`
yeniden çalıştırılır; tamamlanmış dosyalar korunur, yayımlanmamış deneme
teknik kesinti kaydına dönüştürülür. Tüm koşular sonlandığında çıktı
denetimi güncel 240 satırlık raporu üretir.
