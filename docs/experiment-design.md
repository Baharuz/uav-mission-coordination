# 240 koşuluk deney düzeni

20 Aralık 2026. Bu belge deney girdilerini tanımlar.
Tüm koşular planlama durumundadır. Sayısal enerji, rüzgâr ve odometri
değerleri simülasyon için önerilen deney girdileridir. Pilot koşular enerji modelinin kalibrasyonunu ve engelli harita
rotasının doğrulanmasını kapsayacaktır.

## Harita ve zorluk

Harita ve zorluk ayrı iki faktördür. Her iki harita aynı 40 × 40 m
yerel NED alanını, aynı 4 × 4 tarama gridini (6 m hücre kenarı, 16
hücre), aynı üç kalkış yerini ve başlangıçta %100 pili kullanır.
Grid kuzey ve doğu yönlerinde 8–32 m alanı kaplar.

| Harita | Engel sayısı | Engel taban alanı | Tarama alanı içindeki engel alanı oranı |
|---|---:|---:|---:|
| Açık | 0 | 0 m² | %0 |
| Engelli | 4 | 32 m² | %5,56 |

Engelli haritada her engelin N/E boyutu 2 × 4 m, yüksekliği 18 m'dir.
Merkezler ortak NED çerçevesinde (14,14), (14,26), (26,14) ve
(26,26) metredir. Hiçbir tarama hücresinin hedef merkezi engel
tabanında kalmaz. Bu geometrinin Gazebo dünyasına aktarılıp engelli
rota davranışının pilot testte doğrulanması gerekir.

### Altı deney koşulu

Enerji tüketimi, simülasyon saniyesi başına nominal pil yüzde
puanı olarak uygulanacak deney girdisidir. Rüzgâr doğuya doğru
ortalama değer ve sıfır ortalamalı hamle standart sapması ile
tanımlanır. Odometri girdisinde kuzeye sabit sapma, yatay eksen
başına bağımsız sıfır ortalamalı gürültü ve ölçüm gecikmesi vardır.

| Harita | Zorluk | Enerji (yüzde puan/s) | Rüzgâr + hamle std. (m/s) | Kuzey sapması (m) | Gerçek gürültü std./eksen (m) | Gecikme (ms) | Bildirilen std./eksen (m) |
|---|---|---:|---|---:|---:|---:|---:|
| Açık | Kolay | 0,20 | 0 + 0 | 0 | 0,05 | 0 | 0,05 |
| Açık | Orta | 0,35 | 2 + 0,5 | 0,40 | 0,10 | 150 | 0,05 |
| Açık | Zor | 0,50 | 4 + 1,0 | 0,80 | 0,20 | 350 | 0,60 |
| Engelli | Kolay | 0,20 | 0 + 0 | 0 | 0,05 | 0 | 0,05 |
| Engelli | Orta | 0,35 | 2 + 0,5 | 0,40 | 0,10 | 150 | 0,05 |
| Engelli | Zor | 0,50 | 4 + 1,0 | 0,80 | 0,20 | 350 | 0,60 |

Aynı zorluk girdileri iki haritada da korunur. Engellerin etkisi
gerçekleşen rota uzunluğu, süre, enerji tüketimi ve hata ölçümleriyle
gözlemlenir. Zorluk, üç girdiyi birlikte değiştirir. Tek tek girdilerin
nedensel etkisini ölçmek için önceki bağımsız odometri kabul testleri
ve ayrıca kontrollü pilot koşular kullanılabilir.

## Gerçek hata ve bildirilen belirsizlik

Gerçek konum hatası, EKF2'nin yerel konum kestirimi ile aynı simülasyon
zamanındaki Gazebo referansının farkıdır. Yatay RMSE,
`sqrt(mean((N_est − N_truth)^2 + (E_est − E_truth)^2))` kullanılarak
koşu sonuçlarından hesaplanacaktır. Bu sonuç deneyden önce bilinmez.

Gecikme dışarıda tutulduğunda enjeksiyonun beklenen yatay RMS değeri
`sqrt(bias² + 2 × noise_std²)` olur. Bildirilen standart sapma
ise odometri kovaryansına yazılan bağımsız girdidir. EKF2'nin
çıktısındaki yatay belirsizlik ayrıca kaydedilir.

| Zorluk | Enjekte edilen beklenen yatay RMS (m, gecikmesiz) | Odometriye bildirilen eksen std. (m) | Bildirilen yatay RMS (m) |
|---|---:|---:|---:|
| Kolay | 0,071 | 0,05 | 0,071 |
| Orta | 0,424 | 0,05 | 0,071 |
| Zor | 0,849 | 0,60 | 0,849 |

Bu değerlerin ilk ve üçüncü sütunları teorik girdi büyüklükleridir.
Aracın hareketi sırasında gecikmenin ve kestiricinin etkisiyle gerçek
RMSE farklı olabilir. Önceki [EKF2 odometri doğrulamasında](px4-ekf2-odometry.md)
sabit hata ve gecikme koşullarının RMSE'yi artırdığı, bildirilen
belirsizliğin ise yaklaşık 0,055 m kaldığı ölçülmüştü.

## Dört yapılandırma

| Yapılandırma | Enerji kararı | Görev devri |
|---|---|---|
| Y1 | Sabit %20 | Kapalı |
| Y2 | Sabit %20 | Açık |
| Y3 | Rota + belirsizlik | Kapalı |
| Y4 | Rota + belirsizlik | Açık |

Her harita-zorluk çifti 101–110 numaralı on tohumun her birinde
dört yapılandırmayla yürütülür. Bir tohum için aynı rastgele
odometri gürültüsü ve rüzgâr hamleleri tüm yapılandırmalarda
simülasyon zamanı ve araç kimliğine göre eşleştirilir.

| Faktör | Koşu sayısı |
|---|---:|
| Her harita × zorluk çifti | 40 |
| Her yapılandırma | 60 |
| Her harita | 120 |
| Toplam | 240 |

[Makinece okunabilir deney tanımı](../simulation/experiments/design.json)
ve [240 koşuluk manifest](../simulation/experiments/run-matrix.csv)
hazırlandı. Kontrolde 240 benzersiz kombinasyon, her harita-zorluk
çiftinde 40 koşu ve her tohum için dört eşleştirilmiş yapılandırma
doğrulandı. Manifest aşağıdaki komutla yeniden üretilebilir.

```bash
python3 simulation/experiments/generate_matrix.py
```

### Tek ayarla yapılandırma seçimi

Y1–Y4 seçiminde enerji yöntemi ve devir durumu doğrudan
`design.json` dosyasından okunur. Ayrı enerji ve devir seçenekleri
girilmez. Seçilen yapılandırma etkin ayarlarını JSON olarak standart
çıktıya yazar ve ilgili 60 koşuluk planı üretir.

```bash
python3 simulation/experiments/generate_matrix.py --configuration Y1
python3 simulation/experiments/generate_matrix.py --configuration Y2
python3 simulation/experiments/generate_matrix.py --configuration Y3
python3 simulation/experiments/generate_matrix.py --configuration Y4
```

Yapılandırma belirtilmediğinde tüm 240 koşu oluşturulur. Dört
alt matrisin birleşimi ana matrisle tam eşleşir. Etkin ayarların
[test çıktısı](validation/experiment-config-selection.txt) saklandı.
Bu seçim plan üretiminde kullanılmaktadır. Canlı deney yürütücüsü
daha sonra bu satırlardaki etkin ayarları okuyacaktır.

## 60 eşleştirilmiş grup

Her harita-zorluk çifti için 101–110 tohumları kullanılır.
`group_key` harita, zorluk ve tohumu birleştirir.
[60 grubun kayıtları](../simulation/experiments/paired-groups.csv)
ve ana matristeki her grubun dört koşusu aynı başlangıç pilini,
araçların NED kalkış konumlarını, tohumunu, enerji/rüzgâr ve
odometri parametrelerini taşır.

Dış olaylar, görev başlangıcından itibaren geçen simülasyon
saniyesiyle planlanır. Aşağıdaki zamanlar deney tasarımında
sabitlenen varsayımsal girdilerdir ve dört yapılandırmada aynıdır.

| Olay | Hedef | Simülasyon zamanı |
|---|---|---:|
| Bağlantı kesintisi | UAV-002 | 60 s |
| Bağlantının geri gelmesi | UAV-002 | 70 s |
| Ortak dönüş | Üç araç | 180 s |

Olay takvimi çalıştırıcı için planlanan girişlerdir. Başlangıç NED
konumlarının D değeri 0 m, tüm araçların başlangıç pili %100'dür.
Gruptaki dört koşunun aynı rastgele dış etki dizisini kullanması
için tohum ve simülasyon zamanı/araç kimliğine göre örnekleme
kuralı ortak kalır. [Eşleştirme doğrulama çıktısı](validation/experiment-pairing.txt).

## Çıktı denetimi

[240 koşunun sonuç dosyası sözleşmesi, geçerli koşu kuralı ve teknik tekrar doğrulaması](experiment-output-audit.md).
