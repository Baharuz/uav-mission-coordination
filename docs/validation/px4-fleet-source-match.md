# Üç kaynakta canlı PX4 ölçüm eşleştirmesi

Kayıt zamanı (UTC) 2026-12-20T13:39:53.369Z. Üç araç yerde ve bağlıydı. ATLAS, Europe/Istanbul zaman diliminde çalıştı. Gerçek API yanıtı korunarak sonraki filo yoklaması ekran görüntüsü alınana kadar durduruldu. PostgreSQL satırları seri numarası, milisaniyeye kesilmiş ölçüm ve kayıt zamanları ve araç çerçevesi kimliğiyle eşleştirildi.

| Araç | Kaynak | Ölçüm zamanı | Kuzey (m) | Doğu (m) | Aşağı (m) | Yatay belirsizlik (m) | Pil (%) |
|---|---|---|---:|---:|---:|---:|---:|
| UAV-001 | PostgreSQL #7437 | 2026-12-20T13:39:52.170916Z | -0.017571518197655678 | -0.025644337758421898 | -0.02776297926902771 | 0.15136617537129327 | 100 |
| UAV-001 | /api/fleet | 2026-12-20T13:39:52.170Z | -0.017571518197655678 | -0.025644337758421898 | -0.02776297926902771 | 0.15136617537129327 | 100 |
| UAV-001 | ATLAS (TSİ) | 20.12.2026 16:39:52 | -0.02 | -0.03 | -0.03 | 0.15 | 100 |
| UAV-002 | PostgreSQL #7438 | 2026-12-20T13:39:52.239320Z | -0.012710765935480595 | -0.01792672462761402 | 0.04077965021133423 | 0.15168316685598157 | 100 |
| UAV-002 | /api/fleet | 2026-12-20T13:39:52.239Z | -0.012710765935480595 | -0.01792672462761402 | 0.04077965021133423 | 0.15168316685598157 | 100 |
| UAV-002 | ATLAS (TSİ) | 20.12.2026 16:39:52 | -0.01 | -0.02 | 0.04 | 0.15 | 100 |
| UAV-003 | PostgreSQL #7436 | 2026-12-20T13:39:52.167127Z | -0.022279731929302216 | 0.0004192753112874925 | 0.04165166616439819 | 0.15115975040537358 | 100 |
| UAV-003 | /api/fleet | 2026-12-20T13:39:52.167Z | -0.022279731929302216 | 0.0004192753112874925 | 0.04165166616439819 | 0.15115975040537358 | 100 |
| UAV-003 | ATLAS (TSİ) | 20.12.2026 16:39:52 | -0.02 | 0.00 | 0.04 | 0.15 | 100 |

## Birim ve yuvarlama farkları

- PostgreSQL ve API konum ve yatay belirsizliği metre, pili tam sayı yüzde olarak saklıyor/döndürüyor. Eşleşen satırlarda tüm sayısal değerler eşit.
- PostgreSQL zaman damgası mikrosaniye hassasiyetinde. API UTC ISO 8601 zamanını milisaniyeye kesiyor. ATLAS, TSİ (UTC+3) olarak saniye hassasiyetinde gösteriyor.
- ATLAS NED ve yatay belirsizliği iki ondalık basamakla gösteriyor. En büyük teorik yuvarlama farkı 0,005 m. Pilde sayısal fark yok.
- Karşılaştırmada araçların yerel NED koordinatları kullanıldı. Bu oturumda ortak görev çerçevesi tanımlı değildi ve ATLAS ilgili sütunu boş gösterdi.
- Belirsizlik, konumdan ayrı bir mesajdır. Belirsizlik alım zamanları da üç kaynakta eşleşti.

| Araç | PostgreSQL belirsizlik zamanı (UTC) | API (UTC) | ATLAS (TSİ) |
|---|---|---|---|
| UAV-001 | 2026-12-20T13:39:52.170951Z | 2026-12-20T13:39:52.170Z | 20.12.2026 16:39:52 |
| UAV-002 | 2026-12-20T13:39:52.239371Z | 2026-12-20T13:39:52.239Z | 20.12.2026 16:39:52 |
| UAV-003 | 2026-12-20T13:39:52.167165Z | 2026-12-20T13:39:52.167Z | 20.12.2026 16:39:52 |

## Ölçülen en büyük yuvarlama farkları

| Araç | En büyük NED farkı (m) | Belirsizlik farkı (m) |
|---|---:|---:|
| UAV-001 | 0.004356 | 0.001366 |
| UAV-002 | 0.002711 | 0.001683 |
| UAV-003 | 0.002280 | 0.001160 |

[ATLAS ekran görüntüsü](px4-fleet-source-match.png)
