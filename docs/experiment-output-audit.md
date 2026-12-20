# Deney çıktılarının denetimi ve geçerli koşu kuralı

Ana deney planındaki 240 `run_key`, sonuç dosyasındaki sabit `run_id` olarak kullanılır. Her harita, zorluk, tohum ve Y1–Y4 birleşimi için tek bilimsel sonuç seçilir. Teknik tekrar aynı kimlikle yeni `attempt_no` alır. Önceki dosya ve kesinti gerekçesi saklanır.

## Sonuç dosyası sözleşmesi

Her tamamlanmış kayıt `results/<run_id>--attempt-<attempt_no>.json` şeklinde saklanır. Yürütücü yazmayı bitirinceye kadar `.json.partial` uzantısı kullanmalı, tamamlanan JSON'u mevcut dosyayı ezmeden yayımlamalıdır. Denetleyici kaynak dosyaları değiştirmez.

| Alan | Kural |
|---|---|
| `run_id`, `attempt_no` | Planda bulunan kimlik, 1'den başlayan ardışık tam sayı |
| `schema_version`, `design_version` | İkisi de 1 |
| `version` | Kullanılan kodun 40 basamaklı Git commit SHA'sı |
| `settings` | Plan satırının `run_key` ve `status` dışındaki bütün sütunları, CSV'deki metin değerleriyle |
| `started_at`, `finished_at` | Zaman dilimi içeren ISO 8601 zamanları, kronolojik sıra |
| `events` | Planlanan her olay için `type`, `vehicle` (varsa), `scheduled_s`, `status`, `observed_at_s` ve gerektiğinde `reason` |
| `result` | `outcome`, `reason`, `elapsed_sim_s`, `data_complete`; bilimsel sonuçlarda ayrıca `cells_total`, `cells_visited`, `deadline_met`, `vehicles` |
| `vehicles` | UAV-001–003 her biri bir kez, `serial`, `classification`, `landed_at`, `remaining_battery_pct`; eksik pil için `battery_missing_reason`, başarısız dönüş için `reason` |

Olay durumları `applied`, `not_reached` ve `skipped` olabilir. Gerçekleşen olayın zaman farkı en çok 0,05 simülasyon saniyesidir. Koşu olay zamanından önce biterse `not_reached` kullanılır. Zamanı gelen atlanmış olayın gerekçesi zorunludur. Planlı bağlantı kesintisi, tekrar bağlanma ve ortak dönüş her biri ayrı izlenir.

## Geçerli koşu kuralı

Plan eşleşmesi, sürüm, etkin ayarlar, olay kayıtları, zaman ve sonuç bütünlüğü doğrulanır. Bilimsel sonuç için dört durumdan birine sahip her aracın kaydı bulunmalıdır: `early_return`, `common_return`, `energy_depleted`, `return_incomplete`. Başarılı dönüşte iniş zamanı, bilinmeyen pilde eksiklik gerekçesi zorunludur. Kapsama ve son tarih sonucu kaydedilir.

- `success`: 16 hücrenin tamamı ziyaret edilmiş, üç araç güvenli dönmüş ve son tarih karşılanmıştır.
- `mission_failure`: Kayıt bütünlüğü sağlanmış ancak kapsama, güvenli dönüş veya son tarih şartlarından en az biri sağlanamamıştır. Geçerli başarısız uçuş 240 koşunun sonuçlarına dahil edilir, tekrar edilmez.
- `technical_interruption`: Simülatör/yürütücü arızası veya kayıt altyapısı kesintisi nedeniyle bilimsel sonucun tamamı elde edilememiştir. `data_complete=false` ve somut gerekçe saklanır. İlk dosya korunur; aynı `run_id` ile sonraki `attempt_no` üzerinden yeni deneme yapılır.

Planlanan stres etkileri ve enerji tükenmesi görev sonucunun parçasıdır. Yarım, okunamayan veya sözleşmeye uymayan kayıt incelemeye alınır. Teknik kesinti gerekçesi doğrulanmadan bilimsel sonuç olarak seçilemez veya otomatik tekrar yetkisi vermez. Yinelenen deneme numarası ve sıra boşluğu da düzeltme gerektirir. Geçerli bir sonuçtan sonraki ek deneme işaretlenir; ilk sonuç seçili kalır. Çalışmanın tamamında tek kod sürümü kullanılır.

## Çalıştırma

```bash
python3 simulation/experiments/verify_output_audit.py
python3 simulation/experiments/audit_outputs.py \
  --results-dir simulation/experiments/results \
  --version "$(git rev-parse HEAD)" \
  --report docs/validation/experiment-audit-current.json
```

Denetim 240 satırlık CSV ve ayrıntılı JSON üretir. Çıkış kodu `0` tüm 240 geçerli sonuç ve sıfır denetim sorunu olduğunda, `1` eksik koşu veya denetim sorunu olduğunda döner. Raporu sonuç klasörünün dışında saklayın. Canlı deney yürütücüsünün kayıtlarını bu sözleşmede üretmesi gerekir.

## Doğrulama kayıtları

[Sentetik örnek konsol çıktısı](validation/experiment-audit-sample.txt), [örnek CSV](validation/experiment-audit-sample.csv), [örnek JSON](validation/experiment-audit-sample.json). Bu veri 13 örnek deneme dosyasıyla oluşturulmuştur. İki geçerli başarı, iki geçerli görev başarısızlığı, beş sorunlu koşu, bir teknik tekrar bekleyen koşu, 230 eksik koşu bulunmuştur. İlk teknik dosyanın SHA-256 değeri denetim öncesi ve sonrası eşleşmiştir.

[Güncel deney CSV](validation/experiment-audit-current.csv) ve [JSON](validation/experiment-audit-current.json) gerçek bilimsel çıktı klasöründe henüz sonuç olmadığını gösterir: 240 koşu bekleniyor. Başlangıç/sıfırlama testleri ayrı doğrulama kayıtlarıdır.
