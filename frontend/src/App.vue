<script setup>
import { computed, ref } from 'vue'
import axios from 'axios'

const api = import.meta.env.VITE_API_URL || 'http://localhost:3000'
const apiKey = ref('')
const drones = ref([])
const missions = ref([])
const alerts = ref([])
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const updatedAt = ref(null)
const missionName = ref('')
const creatorId = ref('')
const missionMessage = ref('')
const weather = ref(null)
const weatherError = ref('')
const experiments = ref(null)
const experimentsError = ref('')
const maxExperimentMs = computed(() => Math.max(1, ...(experiments.value?.results || []).map(item => item.ms)))
const indexedResult = computed(() => experiments.value?.results.find(item => item.id === 'telemetry-index'))
const sequentialResult = computed(() => experiments.value?.results.find(item => item.id === 'telemetry-seq'))
const comparisonRatio = computed(() => indexedResult.value && sequentialResult.value ? Math.round(sequentialResult.value.ms / indexedResult.value.ms) : null)
const savingMission = ref(false)
const canCreateMission = computed(() => apiKey.value.trim() && loaded.value)

const activeDrones = computed(() => drones.value.filter(drone => drone.status === 'active').length)
const activeMissions = computed(() => missions.value.filter(mission => mission.status === 'active').length)
const readyDrones = computed(() => drones.value.filter(drone => drone.available).length)
const criticalAlerts = computed(() => alerts.value.filter(alert => alert.severity === 'critical').length)

const statusText = { active: 'Aktif', idle: 'Hazır', maintenance: 'Bakımda', planned: 'Planlandı', completed: 'Tamamlandı', cancelled: 'İptal' }
const severityText = { critical: 'Kritik', warning: 'Uyarı', info: 'Bilgi' }

function formatTime(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('tr-TR', { dateStyle: 'short', timeStyle: 'short' }).format(new Date(value))
}

async function loadDashboard() {
  if (!apiKey.value.trim()) return
  loading.value = true
  error.value = ''
  try {
    const config = { headers: { 'x-api-key': apiKey.value.trim() } }
    const [fleet, missionList, alertList] = await Promise.all([
      axios.get(`${api}/api/fleet`, config),
      axios.get(`${api}/api/missions`, config),
      axios.get(`${api}/api/alerts`, config)
    ])
    drones.value = fleet.data
    missions.value = missionList.data
    alerts.value = alertList.data
    loaded.value = true
    updatedAt.value = new Date()
    try {
      const forecast = await axios.get(`${api}/api/weather`, config)
      weather.value = forecast.data
      weatherError.value = ''
    } catch {
      weather.value = null
      weatherError.value = 'Hava durumu alınamadı. Yenile düğmesiyle yeniden deneyin.'
    }
    try {
      const response = await axios.get(`${api}/api/experiments`, config)
      experiments.value = response.data
      experimentsError.value = ''
    } catch {
      experiments.value = null
      experimentsError.value = 'Deney sonuçları yüklenemedi. Yenile düğmesiyle yeniden deneyin.'
    }
  } catch (requestError) {
    if (requestError.response?.status === 401) error.value = 'Erişim anahtarı geçersiz.'
    else if (requestError.response?.status === 403) error.value = 'Bu anahtarın bu işlem için yetkisi yok.'
    else if (requestError.response?.status === 503) error.value = 'Servis şu anda kullanılamıyor. Biraz sonra yeniden deneyin.'
    else if (!requestError.response) error.value = 'API bağlantısı koptu. Ağ bağlantısını ve API sunucusunu kontrol edip yeniden deneyin.'
    else error.value = 'Veriler yüklenemedi. Yeniden deneyin.'
  } finally {
    loading.value = false
  }
}

async function createMission() {
  missionMessage.value = ''
  if (!missionName.value.trim() || !Number.isSafeInteger(Number(creatorId.value)) || Number(creatorId.value) <= 0) {
    missionMessage.value = 'Görev adı ve geçerli operatör kimliği girin.'
    return
  }
  savingMission.value = true
  try {
    await axios.post(`${api}/api/missions`, { name: missionName.value.trim(), createdBy: Number(creatorId.value) }, {
      headers: { 'x-api-key': apiKey.value.trim() }
    })
    missionName.value = ''
    missionMessage.value = 'Görev oluşturuldu.'
    await loadDashboard()
  } catch (requestError) {
    missionMessage.value = requestError.response?.data?.error || 'Görev oluşturulamadı. Operatör veya yönetici anahtarı kullanın.'
  } finally {
    savingMission.value = false
  }
}

function lockDashboard() {
  apiKey.value = ''
  drones.value = []
  missions.value = []
  alerts.value = []
  loaded.value = false
  updatedAt.value = null
  weather.value = null
  weatherError.value = ''
  experiments.value = null
  experimentsError.value = ''
  missionMessage.value = ''
  error.value = ''
}
</script>

<template>
  <div class="shell">
    <aside class="sidebar">
      <div class="brand"><span class="brand-mark">◈</span><div><strong>ATLAS</strong><small>UAV OPERATIONS</small></div></div>
      <div class="sidebar-label">GÖREV MERKEZİ</div>
      <nav aria-label="Ana menü">
        <a class="nav-link selected" href="#overview"><span>◫</span> Genel bakış</a>
        <a class="nav-link" href="#missions"><span>◎</span> Görevler</a>
        <a class="nav-link" href="#fleet"><span>◇</span> Filo</a>
        <a class="nav-link" href="#alerts"><span>△</span> Uyarılar</a>
        <a class="nav-link" href="#experiments"><span>▥</span> Deneyler</a>
      </nav>
      <div class="sidebar-bottom"><span class="signal-dot"></span> Operasyon paneli <small>PostgreSQL bağlantılı</small></div>
    </aside>

    <main id="overview" class="content">
      <header class="topbar">
        <div class="breadcrumb">OPERASYONLAR <span>/</span> GENEL BAKIŞ</div>
        <div class="top-actions">
          <span v-if="loaded" class="updated">Son güncelleme: {{ formatTime(updatedAt) }}</span>
          <button v-if="loaded" class="ghost-button" type="button" :disabled="loading" @click="loadDashboard">{{ loading ? 'Yükleniyor…' : '↻ Yenile' }}</button>
          <button v-if="loaded" class="ghost-button" type="button" @click="lockDashboard">Çıkış</button>
        </div>
      </header>

      <section class="intro">
        <div><div class="eyebrow"><span class="signal-dot"></span> CANLI OPERASYON GÖRÜNÜMÜ</div><h1>Görev kontrol paneli</h1><p>İHA filosunun, görevlerin ve uyarıların güncel durumu.</p></div>
        <span class="date-pill">{{ formatTime(new Date()) }}</span>
      </section>

      <section v-if="!loaded" class="access-panel" aria-labelledby="access-title">
        <div class="access-icon">◇</div>
        <div><div class="eyebrow">GÜVENLİ ERİŞİM</div><h2 id="access-title">Operasyon verilerine bağlan</h2><p>Size verilen izleyici, operatör veya yönetici anahtarını girin.</p></div>
        <form class="access-form" @submit.prevent="loadDashboard">
          <label for="api-key">API erişim anahtarı</label>
          <div class="input-row"><input id="api-key" v-model="apiKey" type="password" autocomplete="off" placeholder="Erişim anahtarınız" required><button type="submit" :disabled="loading">{{ loading ? 'Bağlanıyor…' : 'Panele bağlan →' }}</button></div>
        </form>
      </section>
      <div v-if="error" class="error-message" role="alert">{{ error }} <button type="button" :disabled="loading" @click="loadDashboard">Yeniden dene</button></div>

      <template v-if="loaded">
        <section class="metrics" aria-label="Operasyon özeti">
          <article class="metric"><div class="metric-label">AKTİF GÖREV <span>◎</span></div><strong>{{ activeMissions }}</strong><p>Toplam {{ missions.length }} görev</p></article>
          <article class="metric"><div class="metric-label">GÖREVDEKİ İHA <span>◇</span></div><strong>{{ activeDrones }}</strong><p>{{ readyDrones }} İHA göreve hazır</p></article>
          <article class="metric"><div class="metric-label">FİLO BOYUTU <span>◫</span></div><strong>{{ drones.length }}</strong><p>Kayıtlı hava aracı</p></article>
          <article class="metric alert-metric"><div class="metric-label">AÇIK UYARI <span>△</span></div><strong>{{ alerts.length }}</strong><p>{{ criticalAlerts }} kritik uyarı</p></article>
        </section>

        <div class="main-grid">
          <section id="missions" class="panel missions-panel" aria-labelledby="missions-title">
            <div class="panel-heading"><div><span class="panel-kicker">OPERASYON AKIŞI</span><h2 id="missions-title">Görevler</h2></div><span class="count-pill">{{ missions.length }} kayıt</span></div>
            <form v-if="canCreateMission" class="create-mission" @submit.prevent="createMission">
              <label for="mission-name">Yeni görev</label>
              <input id="mission-name" v-model="missionName" maxlength="120" placeholder="Görev adı" required>
              <input v-model="creatorId" type="number" min="1" step="1" aria-label="Operatör kullanıcı kimliği" placeholder="Operatör kullanıcı kimliği" required>
              <button type="submit" :disabled="savingMission">{{ savingMission ? 'Kaydediliyor…' : 'Görev oluştur' }}</button>
              <p v-if="missionMessage" role="status">{{ missionMessage }}</p>
            </form>
            <div v-if="missions.length" class="mission-list">
              <article v-for="mission in missions" :key="mission.id" class="mission-row">
                <div class="mission-symbol">◎</div>
                <div class="mission-main"><h3>{{ mission.name }}</h3><p>Görev #{{ mission.id }} · {{ mission.drone_count }} İHA · {{ mission.waypoint_count }} rota noktası</p></div>
                <div class="mission-end"><span class="status" :class="mission.status">{{ statusText[mission.status] || mission.status }}</span><small>{{ formatTime(mission.created_at) }}</small></div>
              </article>
            </div>
            <p v-else class="empty-state">Henüz kayıtlı görev yok.</p>
          </section>

          <section id="alerts" class="panel alerts-panel" aria-labelledby="alerts-title">
            <div class="panel-heading"><div><span class="panel-kicker">DİKKAT GEREKTİRENLER</span><h2 id="alerts-title">Açık uyarılar</h2></div><span class="count-pill">{{ alerts.length }} açık</span></div>
            <div v-if="alerts.length" class="alert-list">
              <article v-for="alert in alerts" :key="alert.id" class="alert-row" :class="alert.severity"><span class="alert-icon">!</span><div><div class="alert-top"><strong>{{ alert.drone_name }}</strong><span>{{ severityText[alert.severity] || alert.severity }}</span></div><p>{{ alert.message }}</p><small>{{ formatTime(alert.raised_at) }}</small></div></article>
            </div>
            <p v-else class="empty-state">Açık uyarı yok. Sistem normal çalışıyor.</p>
          </section>
        </div>

        <section class="panel weather-panel" aria-labelledby="weather-title">
          <div class="panel-heading"><div><span class="panel-kicker">OPEN-METEO</span><h2 id="weather-title">Hava durumu · Ankara</h2></div></div>
          <p v-if="weather?.current" class="weather-data">Sıcaklık: {{ weather.current.temperature_2m }} {{ weather.current_units?.temperature_2m }} · Rüzgâr: {{ weather.current.wind_speed_10m }} {{ weather.current_units?.wind_speed_10m }} · Nem: %{{ weather.current.relative_humidity_2m }}</p>
          <p v-else class="empty-state">{{ weatherError || 'Hava durumu yükleniyor…' }}</p>
        </section>
        <section id="experiments" class="panel experiments-panel" aria-labelledby="experiments-title">
          <div class="panel-heading"><div><span class="panel-kicker">POSTGRESQL · ÖLÇÜM ARŞİVİ</span><h2 id="experiments-title">Deney sonuçları</h2></div><span class="count-pill">Tek çalıştırma</span></div>
          <template v-if="experiments">
            <div class="experiment-summary">
              <div><span class="summary-label">İndeksli sorgu</span><strong>{{ indexedResult?.ms }} ms</strong></div>
              <div><span class="summary-label">Zorlanmış sıralı tarama</span><strong>{{ sequentialResult?.ms }} ms</strong></div>
              <div><span class="summary-label">Bu ölçümde oran</span><strong>{{ comparisonRatio }}×</strong></div>
            </div>
            <div class="experiment-body">
              <div class="chart" role="img" aria-label="Sorgu yürütme süreleri karşılaştırması">
                <div v-for="item in experiments.results" :key="item.id" class="chart-row">
                  <div class="chart-label"><span>{{ item.label }}</span><strong>{{ item.ms }} ms</strong></div>
                  <div class="chart-track"><span class="chart-bar" :class="item.id" :style="{ width: `${Math.max(1.5, item.ms / maxExperimentMs * 100)}%` }"></span></div>
                  <small>{{ item.plan }} · {{ item.buffersHit }} hit / {{ item.buffersRead }} read</small>
                </div>
              </div>
              <div class="experiment-note"><strong>Ölçüm koşulları</strong><p>{{ experiments.method }}</p><p>{{ experiments.caveat }}</p><a href="https://github.com/Baharuz/uav-mission-coordination/blob/feat/soa-requirements/database/performance-results.md" target="_blank" rel="noopener noreferrer">Kaynak ölçümler ↗</a></div>
            </div>
          </template>
          <p v-else class="empty-state">{{ experimentsError || 'Deney sonuçları yükleniyor…' }}</p>
        </section>
        <section id="fleet" class="panel fleet-panel" aria-labelledby="fleet-title">
          <div class="panel-heading"><div><span class="panel-kicker">HAVA ARAÇLARI</span><h2 id="fleet-title">Filo durumu</h2></div><span class="count-pill">{{ drones.length }} İHA</span></div>
          <div v-if="drones.length" class="table-wrap"><table><thead><tr><th>HAVA ARACI</th><th>MODEL</th><th>DURUM</th><th>BATARYA</th><th>SON İRTİFA</th><th>SON SİNYAL</th></tr></thead><tbody>
            <tr v-for="drone in drones" :key="drone.id"><td><span class="drone-icon">◇</span><span class="drone-name">{{ drone.name }}<small>{{ drone.serial_number }}</small></span></td><td>{{ drone.model }}</td><td><span class="status" :class="drone.status">{{ statusText[drone.status] || drone.status }}</span></td><td><div class="battery"><span>{{ drone.battery_percent }}%</span><span class="battery-track"><i :style="{ width: `${drone.battery_percent}%` }" :class="{ low: drone.battery_percent < 20 }"></i></span></div></td><td>{{ drone.altitude_m == null ? '—' : `${drone.altitude_m} m` }}</td><td>{{ formatTime(drone.last_seen) }}</td></tr>
          </tbody></table></div>
          <p v-else class="empty-state">Kayıtlı İHA yok.</p>
        </section>
        <footer>ATLAS · UAV Mission Coordination <span>Veriler PostgreSQL üzerinden sağlanır.</span></footer>
      </template>
    </main>
  </div>
</template>

<style>
.experiments-panel{margin-bottom:18px}.experiment-summary{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;padding:20px 22px}.experiment-summary>div{background:#0d1c30;border:1px solid #294356;border-radius:10px;padding:16px}.summary-label{display:block;color:#85a4b8;font-size:11px;margin-bottom:9px}.experiment-summary strong{font-size:24px;color:#e8f5f2}.experiment-body{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(230px,1fr);gap:26px;padding:4px 22px 24px}.chart{display:grid;gap:18px}.chart-label{display:flex;justify-content:space-between;gap:12px;font-size:12px;margin-bottom:8px}.chart-label span{color:#b9d0de}.chart-label strong{white-space:nowrap}.chart-track{height:12px;border-radius:20px;background:#20384b;overflow:hidden}.chart-bar{display:block;height:100%;border-radius:20px;background:#56d9b5;min-width:2px}.chart-bar.telemetry-seq{background:#f3aa76}.chart-row small{display:block;color:#819eb0;margin-top:6px;font-size:10px}.experiment-note{background:#142a3d;border-left:3px solid #5bd9c2;border-radius:8px;padding:17px;color:#a9c3d0;font-size:12px;line-height:1.5}.experiment-note strong{color:#e5f4f0}.experiment-note a{color:#69dfca;text-decoration:underline}.experiment-note p{margin:10px 0}.weather-panel{margin-bottom:18px}@media(max-width:850px){.experiment-body{grid-template-columns:1fr}}@media(max-width:600px){.experiment-summary{grid-template-columns:1fr}.experiment-body{padding:4px 16px 20px}}

.create-mission{display:flex;flex-wrap:wrap;gap:8px;padding:16px 20px;border-bottom:1px solid #273a50}.create-mission label{width:100%;font-size:12px}.create-mission input{flex:1;min-width:150px;background:#0c1929;color:#e9f0f8;border:1px solid #39556a;border-radius:7px;padding:10px}.create-mission button{background:#57dcc2;color:#0b2530;border:0;border-radius:7px;padding:10px;font-weight:700}.create-mission p{width:100%;font-size:12px;margin:0}.weather-panel{margin-bottom:18px}.error-message button{margin-left:12px;border:1px solid #ffb4a9;background:transparent;color:#ffb4a9;border-radius:5px;padding:5px 9px}.weather-data{padding:4px 22px 18px;color:#b6c9d6;font-size:13px}

*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#0b1423;color:#e9f0f8;font-family:Inter,Arial,sans-serif}button,input{font:inherit}button{cursor:pointer}button:disabled{opacity:.55;cursor:wait}a{color:inherit;text-decoration:none}.shell{min-height:100vh;display:flex}.sidebar{width:234px;flex:none;background:#0d192b;border-right:1px solid #23344b;padding:29px 15px;display:flex;flex-direction:column;position:sticky;top:0;height:100vh}.brand{display:flex;align-items:center;gap:11px;padding:0 13px 47px}.brand-mark{font-size:34px;color:#5de2cb}.brand strong{display:block;letter-spacing:.2em;font-size:19px}.brand small{display:block;color:#6e91a7;letter-spacing:.19em;font-size:9px;margin-top:4px}.sidebar-label{color:#67809b;font-size:10px;letter-spacing:.16em;padding:0 14px 13px;font-weight:700}.sidebar nav{display:grid;gap:5px}.nav-link{display:flex;align-items:center;gap:13px;padding:13px 14px;border-radius:9px;color:#97aabd;font-size:13px}.nav-link span{font-size:19px;width:20px;text-align:center}.nav-link:hover,.nav-link.selected{background:#18364a;color:#76e5d0}.sidebar-bottom{margin-top:auto;padding:17px 12px;border-top:1px solid #26374d;font-size:12px;color:#c4d2df}.sidebar-bottom small{display:block;margin:7px 0 0 18px;color:#71899e}.signal-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#54d8ae;box-shadow:0 0 10px #54d8ae;margin-right:7px}.content{flex:1;min-width:0;max-width:1600px;margin:auto;padding:0 34px 28px}.topbar{height:70px;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #23344b}.breadcrumb,.eyebrow,.panel-kicker{font-size:10px;font-weight:700;letter-spacing:.18em;color:#78adba}.breadcrumb span{padding:0 11px;color:#557086}.top-actions{display:flex;align-items:center;gap:10px}.updated{font-size:11px;color:#8298a8}.ghost-button{border:1px solid #334b60;background:#142238;color:#d3e3ef;border-radius:7px;padding:8px 12px}.ghost-button:hover{border-color:#5fdac7}.intro{display:flex;justify-content:space-between;align-items:end;gap:20px;margin:38px 0 27px}.intro h1{margin:11px 0;font-size:clamp(26px,3vw,37px);letter-spacing:-.035em}.intro p{color:#91a8bb;margin:0;font-size:13px}.date-pill{border:1px solid #34485e;color:#a8c3d1;border-radius:7px;padding:10px 12px;font-size:11px;white-space:nowrap}.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:15px}.metric,.panel,.access-panel{background:#122136;border:1px solid #294056;border-radius:12px}.metric{min-height:137px;padding:20px 21px}.metric-label{display:flex;justify-content:space-between;color:#8ca4b8;font-size:10px;font-weight:700;letter-spacing:.13em}.metric-label span{font-size:19px;color:#5bc8bc}.metric strong{display:block;font-size:36px;line-height:1.1;margin:15px 0 4px}.metric p{color:#8ca4b8;font-size:11px;margin:0}.alert-metric .metric-label span{color:#f2aa69}.main-grid{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(290px,1fr);gap:16px;margin:18px 0}.panel{min-width:0}.panel-heading{display:flex;justify-content:space-between;align-items:center;gap:15px;padding:22px 22px 17px;border-bottom:1px solid #273a50}.panel-heading h2{font-size:18px;margin:5px 0 0}.count-pill{white-space:nowrap;color:#91b2c0;background:#1d3548;border-radius:20px;padding:6px 10px;font-size:10px}.mission-row{display:flex;gap:13px;align-items:center;padding:17px 21px;border-bottom:1px solid #21354a}.mission-row:last-child,.alert-row:last-child{border-bottom:0}.mission-symbol,.drone-icon{display:inline-grid;place-items:center;background:#1c4652;color:#6ee8d1;border-radius:9px;width:35px;height:35px;font-size:22px;flex:none}.mission-main{flex:1;min-width:0}.mission-main h3{font-size:13px;margin:0 0 7px}.mission-main p,.mission-end small,.alert-row small{font-size:10px;color:#8199ad;margin:0}.mission-end{text-align:right;display:grid;justify-items:end;gap:9px}.status{display:inline-block;font-size:10px;font-weight:700;padding:6px 9px;border-radius:20px;color:#a8d7e5;background:#1e3c4b;white-space:nowrap}.status.active{color:#65e2b9;background:#17483f}.status.idle,.status.completed{color:#8fd4e5;background:#174450}.status.maintenance,.status.cancelled{color:#f0b77b;background:#493623}.status.planned{color:#b9b1f5;background:#342e56}.alert-row{display:flex;gap:12px;padding:17px 20px;border-bottom:1px solid #21354a}.alert-icon{display:grid;place-items:center;background:#51412b;color:#ffc17d;border-radius:50%;height:25px;width:25px;font-weight:700;flex:none}.alert-row.critical .alert-icon{background:#5d2d35;color:#ff9aa3}.alert-row>div{min-width:0;flex:1}.alert-top{display:flex;justify-content:space-between;gap:8px;font-size:11px}.alert-top span{color:#eab177}.alert-row.critical .alert-top span{color:#ff9aa3}.alert-row p{font-size:11px;color:#acbecb;margin:8px 0}.fleet-panel{margin-bottom:20px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;text-align:left;min-width:720px}th{font-size:10px;color:#7790a5;letter-spacing:.1em;font-weight:700;padding:16px 20px;background:#15263b}td{border-top:1px solid #263a4e;padding:14px 20px;color:#b6c9d6;font-size:12px}td:first-child{display:flex;align-items:center;gap:10px}.drone-icon{width:30px;height:30px;font-size:18px}.drone-name{color:#e4edf5;font-weight:700}.drone-name small{display:block;color:#7892a6;font-weight:400;margin-top:3px}.battery{display:flex;align-items:center;gap:8px}.battery-track{display:inline-block;width:50px;height:5px;border-radius:5px;background:#294252}.battery-track i{display:block;height:100%;border-radius:5px;background:#56d9b5}.battery-track i.low{background:#f3a46f}.empty-state{padding:25px 21px;color:#8fa9bb;font-size:12px}.access-panel{max-width:730px;padding:30px;display:grid;grid-template-columns:56px 1fr;gap:16px;margin-top:42px}.access-icon{font-size:38px;color:#6ee8d1}.access-panel h2{font-size:21px;margin:7px 0}.access-panel p{color:#95aabd;font-size:13px}.access-form{grid-column:2;display:grid;gap:9px;margin-top:8px}.access-form label{font-size:11px;color:#b8ccda}.input-row{display:flex;gap:8px}.input-row input{min-width:0;flex:1;border:1px solid #39556a;background:#0c1929;color:#e9f0f8;border-radius:7px;padding:11px 12px}.input-row button{border:0;border-radius:7px;background:#57dcc2;color:#0b2530;font-weight:700;padding:11px 17px;white-space:nowrap}.error-message{max-width:730px;color:#ffb4a9;background:#42272c;border:1px solid #76434a;padding:12px 16px;border-radius:8px;font-size:12px}footer{display:flex;justify-content:space-between;gap:12px;color:#68849a;font-size:10px;padding:10px 0 0}footer span{color:#5e798e}:focus-visible{outline:2px solid #63e4ce;outline-offset:3px}@media(max-width:1000px){.metrics{grid-template-columns:repeat(2,1fr)}.main-grid{grid-template-columns:1fr}}@media(max-width:720px){.shell{display:block}.sidebar{width:auto;height:auto;position:static;padding:14px 18px}.brand{padding:0}.sidebar-label,.sidebar nav,.sidebar-bottom{display:none}.content{padding:0 18px 24px}.topbar{height:54px}.updated{display:none}.intro{align-items:start;margin:25px 0;flex-direction:column}.metrics{gap:10px}.metric{padding:16px;min-height:120px}.metric strong{font-size:29px}.access-panel{grid-template-columns:1fr;padding:21px}.access-icon{display:none}.access-form{grid-column:1}.input-row{flex-direction:column}.input-row button{width:100%}.mission-row{padding:15px;gap:9px}.mission-end{max-width:100px}footer{display:block}footer span{display:block;margin-top:5px}}@media(max-width:390px){.metrics{grid-template-columns:1fr 1fr}.metric-label{font-size:9px}.metric p{font-size:10px}}
</style>
