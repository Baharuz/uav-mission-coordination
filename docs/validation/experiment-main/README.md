# Ana deney sonuçları · Ara sonuç

**140/240 geçerli koşu** · 35/60 eşleştirilmiş grup · 144.863 ölçüm satırı

Denetlenen 146 denemede 90 başarı, 50 görev başarısızlığı ve 6 teknik kesinti kaydedildi. Pilotlar ayrı tutuldu.

Her aracın yatay hatası Gazebo referansı ve EKF2 konum kestiriminden yeniden hesaplandı. Örnek sayıları ve karekök ortalama kare hataları araç sonuçlarıyla karşılaştırıldı.

[Sonuçlar](outcomes.csv) · [240 koşunun durumu](audit.csv) · [Deneme geçmişi](audit.json) · [Özet](summary.json)

| Harita | Zorluk | Tohum | Geçerli koşu | Başarı | Görev başarısızlığı | Ham kayıtlar |
|---|---|---:|---:|---:|---:|---|
| open | easy | 101 | 4/4 | 4 | 0 | [open-easy-101](open-easy-101.tar.gz) |
| open | easy | 102 | 4/4 | 4 | 0 | [open-easy-102](open-easy-102.tar.gz) |
| open | easy | 103 | 4/4 | 4 | 0 | [open-easy-103](open-easy-103.tar.gz) |
| open | easy | 104 | 4/4 | 4 | 0 | [open-easy-104](open-easy-104.tar.gz) |
| open | easy | 105 | 4/4 | 4 | 0 | [open-easy-105](open-easy-105.tar.gz) |
| open | easy | 106 | 4/4 | 4 | 0 | [open-easy-106](open-easy-106.tar.gz) |
| open | easy | 107 | 4/4 | 4 | 0 | [open-easy-107](open-easy-107.tar.gz) |
| open | easy | 108 | 4/4 | 4 | 0 | [open-easy-108](open-easy-108.tar.gz) |
| open | easy | 109 | 4/4 | 4 | 0 | [open-easy-109](open-easy-109.tar.gz) |
| open | easy | 110 | 4/4 | 4 | 0 | [open-easy-110](open-easy-110.tar.gz) |
| open | medium | 101 | 4/4 | 4 | 0 | [open-medium-101](open-medium-101.tar.gz) |
| open | medium | 102 | 4/4 | 4 | 0 | [open-medium-102](open-medium-102.tar.gz) |
| open | medium | 103 | 4/4 | 4 | 0 | [open-medium-103](open-medium-103.tar.gz) |
| open | medium | 104 | 4/4 | 4 | 0 | [open-medium-104](open-medium-104.tar.gz) |
| open | medium | 105 | 4/4 | 4 | 0 | [open-medium-105](open-medium-105.tar.gz) |
| open | medium | 106 | 4/4 | 4 | 0 | [open-medium-106](open-medium-106.tar.gz) |
| open | medium | 107 | 4/4 | 4 | 0 | [open-medium-107](open-medium-107.tar.gz) |
| open | medium | 108 | 4/4 | 4 | 0 | [open-medium-108](open-medium-108.tar.gz) |
| open | medium | 109 | 4/4 | 4 | 0 | [open-medium-109](open-medium-109.tar.gz) |
| open | medium | 110 | 4/4 | 4 | 0 | [open-medium-110](open-medium-110.tar.gz) |
| open | hard | 101 | 4/4 | 0 | 4 | [open-hard-101](open-hard-101.tar.gz) |
| open | hard | 102 | 4/4 | 0 | 4 | [open-hard-102](open-hard-102.tar.gz) |
| open | hard | 103 | 4/4 | 0 | 4 | [open-hard-103](open-hard-103.tar.gz) |
| open | hard | 104 | 4/4 | 0 | 4 | [open-hard-104](open-hard-104.tar.gz) |
| open | hard | 105 | 4/4 | 0 | 4 | [open-hard-105](open-hard-105.tar.gz) |
| open | hard | 106 | 4/4 | 0 | 4 | [open-hard-106](open-hard-106.tar.gz) |
| open | hard | 107 | 4/4 | 0 | 4 | [open-hard-107](open-hard-107.tar.gz) |
| open | hard | 108 | 4/4 | 0 | 4 | [open-hard-108](open-hard-108.tar.gz) |
| open | hard | 109 | 4/4 | 0 | 4 | [open-hard-109](open-hard-109.tar.gz) |
| open | hard | 110 | 4/4 | 0 | 4 | [open-hard-110](open-hard-110.tar.gz) |
| obstructed | easy | 101 | 4/4 | 2 | 2 | [obstructed-easy-101](obstructed-easy-101.tar.gz) |
| obstructed | easy | 102 | 4/4 | 2 | 2 | [obstructed-easy-102](obstructed-easy-102.tar.gz) |
| obstructed | easy | 103 | 4/4 | 2 | 2 | [obstructed-easy-103](obstructed-easy-103.tar.gz) |
| obstructed | easy | 104 | 4/4 | 2 | 2 | [obstructed-easy-104](obstructed-easy-104.tar.gz) |
| obstructed | easy | 105 | 4/4 | 2 | 2 | [obstructed-easy-105](obstructed-easy-105.tar.gz) |

## Ham veriyi doğrulama

Depo kökünden aşağıdaki komutları çalıştırın. Bir teknik kesinti olursa ilk kayıt saklanır. Yeni deneme aynı koşu kimliğini ve artan deneme numarasını taşır.

```bash
set -e
source_dir=docs/validation/experiment-main
raw=$(mktemp -d)
(cd "$source_dir" && sha256sum -c SHA256SUMS)
for file in "$source_dir"/*.tar.gz; do tar -xzf "$file" -C "$raw"; done
python3 simulation/experiments/export_study.py --results-dir "$raw/results" --work-dir "$raw/work" --output "$raw/check" --version f6ca3189e804aa82d39a0d96ad078e1d6e4489eb --partial
diff -u "$source_dir/outcomes.csv" "$raw/check/outcomes.csv"
diff -u "$source_dir/audit.csv" "$raw/check/audit.csv"
```
