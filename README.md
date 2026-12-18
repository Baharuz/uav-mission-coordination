# UAV Mission Coordination

Vue dashboard, Node API gateway, gRPC telemetry demo, and PostgreSQL mission database.

For the database course presentation, use the
[slide content](docs/presentation-content.md) and [live demo runbook](docs/demo-runbook.md).

## Run the database-backed dashboard

Install PostgreSQL and create a database named `uav_missions`. From the repository
root, execute the SQL files in order:

```sh
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/001_schema.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/002_logic.sql
psql -v ON_ERROR_STOP=1 -d uav_missions -f database/003_seed.sql
```

Create a restricted `uav_app` login with a private password, then apply
`database/004_permissions.sql` as an administrator. See
[`database/README.md`](database/README.md) for the entity model, access roles,
and performance demonstration.

```sh
cd services/api-gateway
npm install
```

Copy `.env.example` to `.env`, set the actual `DATABASE_URL`, then run `npm start`.
Set three distinct, long random API keys in `.env`. The dashboard asks for one
key before reading data. Viewer keys can read the dashboard; operator and admin
keys can also call the mission procedure endpoints. The admin key can read
`/api/users`, which returns masked email addresses.
Set `FRONTEND_ORIGIN` to the actual Vue development origin if it differs from
`http://localhost:5173`.
In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

The dashboard uses the database-backed `/api/fleet`, `/api/missions`, and
`/api/alerts` endpoints. Set `VITE_API_URL` if the gateway is not on port 3000.
The browser holds the key only in memory, so it must be entered again after a
reload. Use HTTPS when exposing the API beyond localhost. These shared role
keys demonstrate role separation; individual user login and audit trails are
not implemented.
The existing `/api/drones` gRPC endpoint remains a separate telemetry demo and
requires `node services/telemetry-service/server.js`.


## SOA gereksinimleri

Altı katmanlı mimari ve Mermaid diyagramı için [SOA mimarisi](docs/soa-architecture.md), WSDL/XML isteği, gRPC çağrısı, ATLAS görev oluşturma ve Open-Meteo gösterimi için [SOA canlı demo](docs/soa-demo.md) dosyalarına bakın.

Yeni görev oluşturma için operatör veya yönetici API anahtarı ve veritabanındaki operatör/yönetici kullanıcısının kimliği gerekir. WSDL `GET /soap/mission?wsdl` adresinde; SOAP işlemi `POST /soap/mission` adresindedir. Hava durumu `GET /api/weather` üzerinden sunulur ve Open-Meteo erişimi gerektirir.

## API doğrulama ve Postman

`services/api-gateway` klasöründe `npm test` çalıştırın. Testler Open-Meteo başarısını, geçersiz koordinatları, sağlayıcı HTTP hatasını, bağlantı kopmasını ve eksik yanıtı kapsar. Gerçek servis erişimini doğrulamak için API çalışırken `GET /api/weather?latitude=39.93&longitude=32.86` isteğini izleyici anahtarıyla gönderin; internet bağlantısı gerekir.

[Postman koleksiyonunu](postman/uav-soa.postman_collection.json) içe aktarın. `baseUrl`, `apiKey` ve `creatorId` değişkenlerini ayarlayın. Görev oluşturma isteklerinde operatör/yönetici anahtarı, okuma isteklerinde en az izleyici anahtarı kullanılır. Koleksiyon WSDL, SOAP XML, gRPC geçit çağrısı, görev ve hava durumu isteklerini içerir.

ATLAS, API bağlantısı koptuğunda veya servis kullanılamadığında hata ve **Yeniden dene** düğmesini gösterir. Hava durumu alınamazsa ilgili kartta uyarı görünür; **Yenile** ile tekrar istenir.
