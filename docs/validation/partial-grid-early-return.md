# Enerji nedeniyle erken dönüş ve kalan hücreler

20 Aralık 2026. İzole `atlas_energy_partial` PostgreSQL veritabanında
üç araç için altı hücre oluşturuldu. UAV-001 iki hücrenin sahibiydi.
PX4 örneği 9, `MAV_SYS_ID=1`, Gazebo modeli `x500_9` ayrı bir
`atlas-partial-grid` bölümünde çalıştı.

UAV-001'e ilk hücre öncesinde %30, birinci hücre ziyaret edildikten
sonra %19 kontrollü pil girdisi verildi. Mevcut %20 eşiği kullanıldı.
PX4'ün okunan gerçek simülasyon pil değerleri bu iki karar sırasında
%91 ve %86 idi. Kontrollü enerji girdisi nedeniyle ikinci hücreye
geçmeden yerel kalkış noktasına dönüş yapıldı. PX4 iniş ve disarm
bildirdi. ULog'da arm aralığındaki 34 örneğin tümünde dış konum
ve dış yükseklik füzyonu etkin, GNSS konum/hız/yükseklik füzyonu kapalıydı.

| Koşul | Ziyaret edilen, listeden çıkarılan | Kalan hücre kimliği (koşu, satır, sütun) | Durum |
|---|---|---|---|
| Devir kapalı | (1, 1, 1) | (1, 1, 2) | Önceki sahibinde bekliyor |
| Devir açık | (1, 1, 1) | (1, 1, 2) | Devir için hazır |

Hücre 2 her iki sorguda da ziyaret edilmemiş olarak doğrulandı.
Diğer iki aracın kendi grid hücreleri bu listeye dahil edilmedi.
İki koşul aynı gerçek uçuşun PostgreSQL ziyaret kaydından çıkarıldı.
Devir açık kaydı, devredilebilir hücrenin belirlenmesini test eder.
Alıcıya atama, kabul ve yeniden uçuş bu test kapsamında gerçekleşmedi.

## Tekrarlama

İzole veritabanına 001–004, 007–013 migration'larını sırayla uygula
(005 ve 006 kontrol betikleridir). Varsayılan görev 1'e üç aracı ata.

```sql
INSERT INTO mission_assignments(mission_id,drone_id,operator_id)
VALUES (1,2,2),(1,3,2);
INSERT INTO sitl_mission_runs(mission_id,drone_id,altitude_m,mission_frame_id)
VALUES (1,1,8,'gazebo-default-world-ned'),
       (1,2,12,'gazebo-default-world-ned'),
       (1,3,16,'gazebo-default-world-ned');
INSERT INTO sitl_mission_cells(mission_id,cell_row,cell_column,
  drone_id,visit_order,north_m,east_m)
VALUES (1,1,1,1,1,3,0),(1,1,2,1,2,3,3),
       (1,2,1,2,1,6,0),(1,2,2,2,2,6,3),
       (1,3,1,3,1,9,0),(1,3,2,3,2,9,3);
```

[GNSS'siz grid kurulumundaki](../px4-ned-grid.md) başlangıç ayarlarıyla
instance 9, pose `0,0,0,0,0,0` ve `MAV_SYS_ID=1` kullan.
Odometri besleyicisindeki eşleme `(1,14549,"x500_9")` olmalıdır.
PX4 çalışma dizininden bağımsız MAVSDK kanalını aç.

```bash
"$PX4_PACKAGE/bin/px4-mavlink" --instance 9 start \
  -u 14889 -o 14849 -t 127.0.0.1 -m onboard -r 400000
for stream in ESTIMATOR_STATUS SYS_STATUS; do
  "$PX4_PACKAGE/bin/px4-mavlink" --instance 9 stream -u 14889 -s "$stream" -r 2
done
```

Test veritabanı URL'sini ayarla ve depodan test betiğini çalıştır.

```bash
python3 simulation/verify_partial_grid.py
for mode in closed open; do
  psql "$DATABASE_URL" --csv -v run_id=1 -v serial=UAV-001 \
    -v handoff_mode="$mode" -f database/examples/iha-kalan-hucreler.sql \
    > "docs/validation/partial-grid-$mode.csv"
done
```

- [PX4, SQL ve ULog kabul çıktısı](partial-grid-early-return.txt)
- [Devir kapalı kalan hücreler](partial-grid-closed.csv)
- [Devir açık kalan hücreler](partial-grid-open.csv)
