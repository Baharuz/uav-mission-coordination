# SITL hücre yetkisi çakışma testi

20 Aralık 2026. `014_sitl_cell_authority.sql` migration'ı yalnızca
`atlas_energy_partial` test veritabanına uygulandı ve tekrar uygulama
kontrolü geçti. Hücre bileşik kimliği için tek yetki satırı vardır.
Yetki, bırakılmadığı ve sunucu saatine göre bitiş zamanı geçmediği
sürece aktiftir.

`accept_sitl_cell_authority` kabul isteğini ve
`release_sitl_cell_authority` bırakma isteğini aynı hücre satırına
`FOR UPDATE` kilidi alarak değerlendirir. Başarılı kabul sürümü bir
artırır. Eski yetki aktifken kabul reddedilir. Kabul süresi geçmiş
mesaj reddedilir. Sürüm veya sahip eşleşmezse yetki değişmez. Tüm
denemeler `sitl_cell_authority_events` tablosuna yazılır.

## Sonuç

| Hücre | Senaryo | Sonuç | Etkin sahip/sürüm |
|---|---|---|---|
| (1,1,2) | Eski sahip bağlantıyı kaybetti, süre dolmadı | previous_authority_active | UAV-001 / 1 |
| (1,1,2) | Eski süre doldu, kabul gecikti | acceptance_deadline_expired | Yok |
| (1,1,2) | Süre doldu, taze kabul geldi | accepted | UAV-002 / 2 |
| (1,1,2) | Sürüm 1 kabul isteği tekrar geldi | stale_version | UAV-002 / 2 |
| (1,1,2) | Sürüm 1 bırakma isteği tekrar geldi | stale_version | UAV-002 / 2 |
| (1,2,2) | Bırakma öncesinde kabul | previous_authority_active | UAV-002 / 1 |
| (1,2,2) | Eski sahip yetkiyi bıraktı | released | Yok |
| (1,2,2) | İki aday eşzamanlı kabul gönderdi | accepted ve stale_version | UAV-003 / 2 |

Bağlantı kaybı, eski sahibin veritabanı bağlantısını kapatması ve
bırakma mesajını göndermemesiyle canlandırıldı. Gecikme, gerçek
3,1 saniyelik beklemeyle oluşturuldu. İki aday bağımsız PostgreSQL
bağlantılarından eşzamanlı istek gönderdi. Kazanan aday her koşuda
farklı olabilir ve yalnızca bir kabul başarılı olabilir.

Toplam dokuz kabul/bırakma denemesi kaydedildi. Test hücre yetkisinin
veritabanı protokolünü doğrular. Mevcut PX4 uçuş yürütücüsünün bu yetki
sürümüne göre zamanında komut kesmesi ve yeni görevin uçuşta
devralınması henüz bu teste bağlanmadı.

## Tekrarlama

Önce önceki erken dönüş testindeki gibi yeni bir izole
`atlas_energy_partial` veritabanı ve hücreler oluştur.
Test betiği mevcut test yetkilerini silmez, temiz yetki tabloları gerekir.

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/014_sitl_cell_authority.sql
python3 simulation/verify_cell_authority.py
psql "$DATABASE_URL" --csv -c 'SELECT * FROM sitl_cell_authority_events ORDER BY id'
```

- [Test konsol çıktısı](sitl-cell-authority-test.txt)
- [Kabul ve ret kayıtları](sitl-cell-authority-events.csv)
