# İlk 35 eşleştirilmiş grup · ara inceleme

İlk 140 geçerli ana koşunun 90’ı başarılı, 50’si görev başarısızlığıyla bitti.
Başarısız 50 koşunun tamamında tarama eksik kaldı. 43’ünde en az bir aracın
inişi güvenli nokta kontrolünü de geçemedi. Tüm koşular 240 simülasyon
saniyesi içinde sona erdi. Süreye uymak tek başına başarı sağlamıyor.

## Hangi koşular karşılaştırıldı?

Açık haritada üç zorluk için 101–110, engelli kolay haritada 101–105
tohumları kullanıldı. Her harita, zorluk ve tohum üçlüsünde Y1–Y4'ün dördü
de mevcut. Pilotlar ayrı. Altı teknik kesintinin ilk kayıtları arşivde kaldı.
Her koşu için denetimin seçtiği tek geçerli deneme sayıldı. Bu kesitte
engelli orta ve engelli zor gözlemi yok. Nihai karşılaştırma 60 grup bekliyor.

| Harita ve zorluk | Başarılı görev | Doğrulanan hücre / hedef | Üç araç da güvenle döndü | Süreye uyuldu |
| --- | ---: | ---: | ---: | ---: |
| Açık, kolay | 40/40 | 640/640 | 40/40 | 40/40 |
| Açık, orta | 40/40 | 640/640 | 40/40 | 40/40 |
| Açık, zor | 0/40 | 423/640 | 7/40 | 40/40 |
| Engelli, kolay | 10/20 | 270/320 | 10/20 | 20/20 |

## Aynı tohumda yöntem ve görev devri

Açık zor haritada Y1–Y4 sırasıyla 105, 106, 105 ve 107 hücreyi doğruladı.
Her yapılandırma için hedef 160’tı. Yedi koşuda üç araç da güvenle döndü,
ancak bu koşulda hiçbir ekip 16 hücrenin tamamını doğrulayamadı.

Engelli kolay haritada ilk beş eşleştirilmiş tohum için sonuçlar aşağıda.
Her yapılandırmada beş koşu ve 80 hücre hedefi var.

| Yapılandırma | Enerji kararı | Devir | Başarılı görev | Doğrulanan hücre | Devredilen hücre |
| --- | --- | --- | ---: | ---: | ---: |
| Y1 | Sabit %20 | Kapalı | 5/5 | 80/80 | 0 |
| Y2 | Sabit %20 | Açık | 5/5 | 80/80 | 0 |
| Y3 | Rota ve belirsizlik | Kapalı | 0/5 | 55/80 | 0 |
| Y4 | Rota ve belirsizlik | Açık | 0/5 | 55/80 | 10 |

Y4’te her uçuşta iki hücre devredildi. Y3 ve Y4 her tohumda aynı 11 hücre
sayısına ulaştı. Devir sayısı, devralan aracın o hücreleri taradığını
göstermiyor. Bu beş tohumdan bütün haritalar için yöntem üstünlüğü çıkarılamaz.

## Kayıtlardan tekrar kontrol

[Koşu tablosunda](experiment-main/outcomes.csv) yukarıdaki harita, zorluk
ve tohumları seçin. Kapsama için ziyaret edilen hücreleri ve hedefleri ayrı
ayrı toplayın. Tekrarları ayırmak için koşu kimliği ile deneme numarasını
birlikte kullanın. [Arşivleri doğrulama adımları](experiment-main/README.md)
ham JSON ve ölçümleri açar.

JSON içindeki `result.deadline_met` süre koşuludur. Güvenli dönüş sayımında
üç aracın da `classification` değeri `early_return` veya `common_return`
olmalıdır. `landing_outside_safe_point` nedeni en az bir araçta görüldüğünde
o koşu bir kez sayılır. [Uçuş yürütücüsü](../../simulation/experiments/sitl_runner.py)
inişi Gazebo referansında kalkış noktasına yatay uzaklık en fazla 1,5 m ve
mutlak düşey uzaklık 0,5 m altında olduğunda kabul eder.
