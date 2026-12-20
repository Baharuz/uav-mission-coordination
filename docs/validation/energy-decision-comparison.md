# Sabit eşik ve rota + belirsizlik karar karşılaştırması

20 Aralık 2026. Çevrimdışı karşılaştırma, üç PX4 aracının 17 Aralık
kabul koşusundaki kaydedilmiş konum, belirsizlik, pil ve zaman
damgalarını kullanır. Her senaryoda iki yöntem aynı girdiyi alır.
Eşik çevresini incelemek için pil değerleri kontrollü olarak değiştirilir.
Orijinal pil değeri ayrı sütunda tutulur.

## Deney girdileri

Mevcut sabit yöntemde pil %20'nin altına düştüğünde ayrılma kararı
üretilir ve %20'de göreve devam kararı çıkar. Rota + belirsizlik
yöntemindeki dönüş maliyetleri ve güvenlik payı katsayısı bu çevrimdışı
deneye ait varsayımsal girdilerdir. Bunlar PX4 uçuşlarıyla kalibre edilmemiştir.

| Girdi | Deney değeri |
|---|---:|
| Kısa rota için dönüş maliyeti | 10 yüzde puan |
| Uzun rota için dönüş maliyeti | 16 yüzde puan |
| Temel güvenlik payı | 5 yüzde puan |
| Belirsizlik katsayısı | 10 yüzde puan / m |

Rota yönteminde güvenlik payı temel payın ve belirsizlik katkısının
toplamıdır. Deney karar eşiği dönüş maliyeti ve güvenlik payının
toplamıdır. Güvenlik payı iki ondalığa yuvarlanır. Pil eşikten düşükse
ayrılma, eşikte veya üstündeyse devam kararı kaydedilir. Eksik
belirsizlikte bu yöntem `not_evaluated` ve `uncertainty_missing` kaydeder.
Sabit yöntemde ayrı güvenlik payı hesabı olmadığı için ilgili sütun
boştur, senaryonun dönüş maliyeti karşılaştırma amacıyla saklanır.

## Sonuç

| Araç | Belirsizlik (m) | Kısa rota eşiği (%) | Uzun rota eşiği (%) |
|---|---:|---:|---:|
| UAV-001 | 0,16446 | 16,64 | 22,64 |
| UAV-002 | 0,16389 | 16,64 | 22,64 |
| UAV-003 | 0,13888 | 16,39 | 22,39 |

Üç araç için sabit %20 eşiğinin 0,01 yüzde puan altında ayrılma
kararı, tam eşikte ve hemen üstünde devam kararı doğrulandı. Rota yöntemi
kısa rota senaryosunda %20'de devam, uzun rota senaryosunda %20'de
ayrılma kararı üretti. Bu yöntemin kendi eşik değerinin 0,01 yüzde puan
altında, tam üzerinde ve 0,01 yüzde puan üstünde aynı sınır davranışı
doğrulandı. Orijinal %100 pil değerlerinde her iki yöntem de devam etti.
Üç eksik belirsizlik girdisi rota yönteminde değerlendirme dışı olarak işaretlendi.

45 eşleştirilmiş girdi, toplam 90 karar kaydı üretildi. Bu koşu yöntem
mantığını ve eşik davranışını doğrular. Dönüş maliyeti gerçek uçuşta
ölçülmedi ve görev sahibini değiştiren uçuş komutu gönderilmedi.

## Tekrarlama

```bash
python3 simulation/compare_energy_decisions.py \
  --source docs/validation/px4-decision-history-query.csv \
  --output docs/validation/energy-decision-comparison.csv
```

[90 kararın CSV çıktısı](energy-decision-comparison.csv).
