# Ortak dönüş ve iniş kabul testi

20 Aralık 2026, izole `atlas_common_return` PostgreSQL veritabanı.
PX4 örnekleri 3, 4, 5, MAV_SYS_ID 1, 2, 3 ve Gazebo
`atlas-common-return` bölümünde GNSS füzyonu kapalı üç SITL aracı
kullanıldı. 016 migration'ı dönüş olayını ve araç sonuçlarını saklar.

Altı hücrelik görevde her araca iki hücre verildi. UAV-001 ilk hücre
sonrasında kontrollü %19 pil girdisiyle erken döndü. UAV-002 ve UAV-003
ilk hücreye ulaştıktan sonra ortak dönüş olayını bekledi. UAV-001
disarm olduktan sonra ortak olay bir kez veritabanına yazıldı.
Aynı anahtarla ikinci INSERT denemesi yeni olay oluşturmadı.
Diğer iki araç aynı olayı okudu, yerel kalkış noktalarına döndü ve indi.

| Araç | Sınıflandırma | İniş doğrulama zamanı (TSİ) | Kalan pil |
|---|---|---|---:|
| UAV-001 | Erken döndü | 16:59:11.620 | %80 |
| UAV-002 | Ortak komutla döndü | 16:59:34.721 | %80 |
| UAV-003 | Ortak komutla döndü | 16:59:36.480 | %62 |

Ortak olay zamanı 16:59:11.773 TSİ. UAV-001 inişi olaydan önce,
diğer iki dönüş başlangıcı olaydan sonra doğrulandı. Her üç aracın
iniş kaydı disarm ve yerde olma teyidinden sonra yazıldı. Pil
ölçümü gerçek MAVSDK pil bilgisidir. Erken dönüş tetikleyicisindeki
%19, kontrollü deney girdisiydi. Enerji tükenmesi ve inişin
doğrulanamaması sınıfları yapay sınır örnekleriyle test edildi.
Canlı koşuda bu iki sınıfa giren araç olmadı.

PX4 ULog kayıtları uçuşta dış konum ve yükseklik füzyonunun açık,
GNSS konum, hız ve yükseklik füzyonunun kapalı olduğunu doğruladı.

## Tekrarlama

İzole `atlas_common_return` veritabanına 001–004, 007–013 ve 016
migration'larını uygula (005 ve 006 şema değişikliği değildir).
Önceki [grid kabul kurulumundaki](../px4-ned-grid.md) üç aracı
başlat. Örnekler 3–5, odometri dinleyicileri 14543–14545,
MAVSDK dinleyicileri 15043–15045 ve PX4 MAVLink kaynak portları
15083–15085 kullanıldı.

Görev 1 için üç aracın koşu ve hücre kayıtları:

```sql
INSERT INTO mission_assignments(mission_id,drone_id,operator_id) VALUES (1,2,2),(1,3,2);
INSERT INTO sitl_mission_runs(mission_id,drone_id,altitude_m,mission_frame_id)
VALUES (1,1,8,'gazebo-default-world-ned'),(1,2,12,'gazebo-default-world-ned'),(1,3,16,'gazebo-default-world-ned');
INSERT INTO sitl_mission_cells(mission_id,cell_row,cell_column,drone_id,visit_order,north_m,east_m)
VALUES (1,1,1,1,1,3,0),(1,1,2,1,2,3,3),
       (1,2,1,2,1,4,8),(1,2,2,2,2,4,11),
       (1,3,1,3,1,12,0),(1,3,2,3,2,12,3);
```

Deney veritabanı bağlantısını `DATABASE_URL` ile ayarla:

```bash
python3 simulation/verify_common_return.py --emit &
for id in 1 2 3; do
  python3 simulation/verify_common_return.py --serial "UAV-00$id" &
done
wait
```

- [Dönüş ve iniş zamanları, sınıflandırma ve pil değerleri](sitl-common-return.csv)
- [Olay, uçuş ve ULog doğrulama kaydı](sitl-common-return.txt)
