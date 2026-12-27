# Kalan hücre için aday doğrulaması

20 Aralık 2026. Önceki SITL erken dönüş testinden kalan `(1, 1, 2)`
hücresi ve 17 Aralık tarihli UAV-002/UAV-003 ölçümleri kullanıldı.
Bunlar ayrı kabul koşularından alınmış çevrimdışı test girdileridir.
Süre, maliyet, bağlantı ve konum sağlığı sınır durumları kontrollü
olarak değiştirildi. Karar saati, önceki örneğin karar zamanı olarak
sabitlendi. Böylece ölçüm yaşının hesabı da tekrar edilebilir.

## Kullanılan deney koşulları

| Kontrol | Deney ölçütü |
|---|---|
| Enerji | Pil, iş maliyeti + dönüş maliyeti + güvenlik payını karşılar |
| Bağlantı | Bağlantı kullanılabilir |
| Konum | Geçerli ve ölçüm yaşı 6 saniyeden az |
| Konum kalitesi | Yatay belirsizlik 0,50 m veya altında |
| Dönüş maliyeti | Tahmin mevcut |
| Son tarih | Tahmini hücre bitişi, kararın 30 saniye sonrasını aşmaz |

Enerji hesabı, önceki çevrimdışı enerji karşılaştırmasının güvenlik
payını kullanır. Varsayılan iş maliyeti 4, dönüş maliyeti 10 yüzde
puandır ve varsayılan tamamlanma süresi 12 saniyedir. Bunlar
kalibre edilmemiş deney girdileridir. Adayların ortak görev NED
çerçevesi bu geçmiş anlık görüntülerde bulunmadığı için süre ve
maliyetler bu ölçümlerin geometrisinden hesaplanmadı.

Uygun adaylar arasında tahmini bitiş zamanı, kalan enerji ve son
olarak seri numarası sırasıyla değerlendirilir. Reddedilen her
adayın tüm karşılanmamış koşulları kaydedilir.

## Sonuç

| Senaryo | Seçim | Tahmini bitiş (karardan sonra) | Seçim gerekçesi |
|---|---|---:|---|
| Tek uygun aday | UAV-002 | 12 s | UAV-003 enerjisi yetersiz |
| Eşit adaylar | UAV-002 | 12 s | İki adayın tahminleri eşit, seri numarası belirleyici |
| Uygun aday yok | Yok | — | UAV-002 bağlantısı kesik, UAV-003 son tarihi aşıyor |
| Son tarihe eşit | UAV-002 | 30 s | Tam son tarihteki bitiş kabul edildi |
| Son tarihi aşma | UAV-003 | 12 s | UAV-002 tahmini 31 s |

Bağlantı kesilmesi, geçersiz konum, eski ölçüm, yüksek belirsizlik,
eksik belirsizlik, eksik dönüş maliyeti ve yetersiz enerji ayrı
senaryolarda denendi. 12 senaryo ve 24 aday değerlendirmesi beklendiği
gibi sonuçlandı. Seçim denemeleri çevrimdışı kaydedildi. Canlı
araçta yetki devri veya yeni hücre yürütme komutu verilmedi.

```bash
python3 simulation/verify_handoff_candidates.py \
  --telemetry docs/validation/px4-decision-history-query.csv \
  --cell docs/validation/partial-grid-open.csv \
  --output docs/validation/handoff-candidates.csv
```

[24 aday değerlendirmesinin ayrıntılı CSV çıktısı](handoff-candidates.csv).
