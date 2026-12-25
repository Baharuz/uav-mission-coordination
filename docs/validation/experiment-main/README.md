# Ana deney sonuçları · ilk eşleştirilmiş grup

25 Aralık 2026 tarihli bu ara çıktıda **4/240 geçerli ana koşu** var.
Açık harita, kolay zorluk ve 101 tohumu için Y1–Y4 tamamlandı. Her biri 16
hücreyi ziyaret etti ve üç aracın da inişi kaydedildi. Dört ayrı pilot bu
sayıya dahil edilmedi. Bu grupta enerji nedeniyle görev devri gerçekleşmedi.

| Koşu | Deneme | Süre (sim. s) | Ölçüm satırı | Görev sonucu |
|---|---:|---:|---:|---|
| open-easy-101-Y1 | 1 | 176,880 | 994 | Başarılı |
| open-easy-101-Y2 | 1 | 176,896 | 994 | Başarılı |
| open-easy-101-Y3 | 1 | 176,812 | 993 | Başarılı |
| open-easy-101-Y4 | 2 | 176,872 | 994 | Başarılı |

Y4 ilk denemede teknik kesinti yaşadı. İlk denemeye ait kurtarılmış kayıt
ve boş ölçüm dosyası arşivde korundu. Denetleyici Y4 için ikinci denemeyi
seçti. Böylece beş deneme dosyası dört bilimsel sonuç üretti.

- [Koşu tablosu ve SHA-256 özetleri](outcomes.csv)
- [240 plan satırının durumları](audit.csv) ve [deneme zincirleri](audit.json)
- [Özet](summary.json) ve [ham JSON / CSV arşivi](open-easy-101.tar.gz)

Her aracın örnek sayısı ve yatay konum RMSE değeri Gazebo referansı ile
EKF2 kestirimi arasındaki farklardan yeniden hesaplandı. Toplam 3.975 ölçüm
satırı doğrulandı. Eksik 236 satır bu arşivin kapsamı dışındadır.

## Yeniden doğrulama

Depo kökünden çalıştırın. Denetleyici tüm manifestteki eksikleri saydığı
için ara kayıtta 236 eksik görülmesi beklenir. Sürüm kimliği ham kayıttaki
deney koduna aittir.

```bash
raw=$(mktemp -d)
(cd docs/validation/experiment-main && sha256sum -c SHA256SUMS)
for file in docs/validation/experiment-main/*.tar.gz; do
  tar -xzf "$file" -C "$raw"
done
python3 simulation/experiments/export_study.py \
  --results-dir "$raw/results" --work-dir "$raw/work" \
  --output "$raw/check" --version "$(python3 -c 'import json; print(json.load(open("docs/validation/experiment-main/summary.json"))["version"])')" --partial
diff -u docs/validation/experiment-main/outcomes.csv "$raw/check/outcomes.csv"
```

Nihai dışa aktarma komutunda `--partial` kaldırılır. Yürütücü 240 geçerli
koşu tamamlanınca sonuçları çalışma alanındaki `final/` dizinine kaydeder.
Geçerli görev başarısızlıkları bilimsel sonuç sayılır. Teknik kesintilerin
tümü deneme geçmişinde saklanır.
