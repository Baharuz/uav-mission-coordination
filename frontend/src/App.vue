<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import axios from 'axios'
import MissionsView from './components/MissionsView.vue'
import FleetView from './components/FleetView.vue'
import AlertsView from './components/AlertsView.vue'
import UsersView from './components/UsersView.vue'
import SystemStatusView from './components/SystemStatusView.vue'
import WeatherCard from './components/WeatherCard.vue'
import { fleetStatus, formatTime, roleText, severityText, statusText } from './utils/format'

const api = import.meta.env.VITE_API_URL || 'http://localhost:3000'
const apiKey = ref('')
const role = ref('')
const drones = ref([])
const missions = ref([])
const alerts = ref([])
const operators = ref([])
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const updatedAt = ref(null)
let fleetPoll
let fleetRequest

const validPages = ['overview', 'missions', 'fleet', 'alerts', 'users', 'system']
const activePage = ref('overview')
const selectedMissionId = ref(null)
const selectedDroneId = ref(null)
const selectedAlertId = ref(null)

const primaryNav = [
  { id: 'overview', symbol: '◫', label: 'Genel bakış' },
  { id: 'missions', symbol: '◎', label: 'Görevler' },
  { id: 'fleet', symbol: '◇', label: 'Filo' },
  { id: 'alerts', symbol: '△', label: 'Uyarılar' }
]

const secondaryNav = [
  { id: 'users', symbol: '◉', label: 'Kullanıcılar' },
  { id: 'system', symbol: '❖', label: 'Sistem durumu' }
]

const pageMeta = {
  overview: {
    group: 'OPERASYONLAR',
    crumb: 'GENEL BAKIŞ',
    eyebrow: 'CANLI OPERASYON GÖRÜNÜMÜ',
    title: 'Görev kontrol paneli',
    description: 'İHA filosunun, görevlerin ve uyarıların güncel durumu.'
  },
  missions: {
    group: 'OPERASYONLAR',
    crumb: 'GÖREVLER',
    eyebrow: 'GÖREV PLANLAMA & PROSEDÜRLER',
    title: 'Görev yönetimi',
    description: 'Görev oluşturun, İHA atayın ve durum geçmişini inceleyin.'
  },
  fleet: {
    group: 'OPERASYONLAR',
    crumb: 'FİLO',
    eyebrow: 'HAVA ARACI TELEMETRİSİ',
    title: 'Filo ve telemetri geçmişi',
    description: 'İHA bağlantı durumunu, görev atamalarını ve zaman serisi telemetri kayıtlarını inceleyin.'
  },
  alerts: {
    group: 'OPERASYONLAR',
    crumb: 'UYARILAR',
    eyebrow: 'OLAY & UYARI MERKEZİ',
    title: 'Uyarı yönetimi',
    description: 'Şiddet ve durum bazlı filtreleme yapın, uyarı detaylarını inceleyin ve çözüldü olarak kapatın.'
  },
  users: {
    group: 'YÖNETİM',
    crumb: 'KULLANICILAR',
    eyebrow: 'ROL AYRIMI & VERİ MASKELEME',
    title: 'Maskeli kullanıcı listesi',
    description: 'Yönetici yetkisiyle PostgreSQL v_users_masked görünümündeki kullanıcı kayıtlarını görüntüleyin.'
  },
  system: {
    group: 'MİMARİ',
    crumb: 'SİSTEM DURUMU',
    eyebrow: 'SOA & APACHE CAMEL ESB MİMARİSİ',
    title: 'Sistem ve entegrasyon durumu',
    description: 'REST, gRPC, SOAP/WSDL, UDDI, RabbitMQ ve Apache Camel ESB bileşenlerinin canlı durumu ve iletişim akışları.'
  }
}

const currentMeta = computed(() => pageMeta[activePage.value] || pageMeta.overview)
const activeDrones = computed(() => drones.value.filter(drone => drone.connected !== false && drone.status === 'active').length)
const activeMissions = computed(() => missions.value.filter(mission => mission.status === 'active').length)
const readyDrones = computed(() => drones.value.filter(drone => drone.connected !== false && drone.available).length)
const criticalAlerts = computed(() => alerts.value.filter(alert => alert.severity === 'critical').length)

function navBadge(id) {
  if (!loaded.value) return ''
  if (id === 'missions') return missions.value.length
  if (id === 'fleet') return drones.value.length
  if (id === 'alerts') return alerts.value.length
  if (id === 'users') return role.value === 'admin' ? 'ADMIN' : ''
  if (id === 'system') return 'SOA'
  return ''
}

function setPage(pageId) {
  if (!validPages.includes(pageId)) return
  activePage.value = pageId
  if (window.location.hash !== `#${pageId}`) {
    window.history.replaceState(null, '', `#${pageId}`)
  }
}

function syncFromHash() {
  const hash = window.location.hash.replace(/^#/, '')
  if (validPages.includes(hash)) {
    activePage.value = hash
  }
}

function openMission(missionId) {
  selectedMissionId.value = missionId
  setPage('missions')
}

function openDrone(droneId) {
  selectedDroneId.value = droneId
  setPage('fleet')
}

function openAlert(alertId) {
  selectedAlertId.value = alertId
  setPage('alerts')
}

async function loadDashboard() {
  if (!apiKey.value.trim()) return
  fleetRequest?.abort()
  loading.value = true
  error.value = ''
  try {
    const config = { headers: { 'x-api-key': apiKey.value.trim() }, timeout: 5000 }
    const [sessionRes, fleet, missionList, alertList] = await Promise.all([
      axios.get(`${api}/api/session`, config),
      axios.get(`${api}/api/fleet`, config),
      axios.get(`${api}/api/missions`, config),
      axios.get(`${api}/api/alerts`, config)
    ])
    role.value = sessionRes.data?.role || ''
    drones.value = fleet.data
    missions.value = missionList.data
    alerts.value = alertList.data

    if (role.value === 'operator' || role.value === 'admin') {
      try {
        const opRes = await axios.get(`${api}/api/operators`, config)
        operators.value = opRes.data || []
      } catch {
        operators.value = []
      }
    } else {
      operators.value = []
    }

    if (!selectedMissionId.value && missions.value.length) {
      selectedMissionId.value = missions.value[0].id
    }
    if (!selectedDroneId.value && drones.value.length) {
      selectedDroneId.value = drones.value[0].id
    }
    if (!selectedAlertId.value && alerts.value.length) {
      selectedAlertId.value = alerts.value[0].id
    }

    loaded.value = true
    updatedAt.value = new Date()
  } catch (requestError) {
    if (requestError.response?.status === 401) {
      lockDashboard()
      error.value = 'Erişim anahtarı geçersiz.'
    } else if (requestError.response?.status === 503) {
      error.value = 'Veritabanı bağlantısı şu anda kullanılamıyor.'
    } else {
      error.value = 'Veriler yüklenemedi. API bağlantısını kontrol edin.'
    }
  } finally {
    loading.value = false
  }
}

async function refreshFleet() {
  if (!loaded.value || loading.value || activePage.value !== 'fleet' || fleetRequest) return
  const request = new AbortController()
  fleetRequest = request
  try {
    const { data } = await axios.get(`${api}/api/fleet`, {
      headers: { 'x-api-key': apiKey.value.trim() }, signal: request.signal, timeout: 5000
    })
    if (!request.signal.aborted && !loading.value) drones.value = data
  } catch (requestError) {
    if (!request.signal.aborted && requestError.response?.status === 401) lockDashboard()
  } finally {
    fleetRequest = null
  }
}

function lockDashboard() {
  fleetRequest?.abort()
  apiKey.value = ''
  role.value = ''
  drones.value = []
  missions.value = []
  alerts.value = []
  operators.value = []
  selectedMissionId.value = null
  selectedDroneId.value = null
  selectedAlertId.value = null
  loaded.value = false
  updatedAt.value = null
  error.value = ''
}

onMounted(() => {
  syncFromHash()
  fleetPoll = window.setInterval(refreshFleet, 2000)
  window.addEventListener('hashchange', syncFromHash)
})

onUnmounted(() => {
  window.clearInterval(fleetPoll)
  fleetRequest?.abort()
  window.removeEventListener('hashchange', syncFromHash)
})
</script>

<template>
  <div class="shell">
    <aside class="sidebar">
      <div class="brand">
        <span class="brand-mark">◈</span>
        <div><strong>ATLAS</strong><small>UAV OPERATIONS</small></div>
      </div>

      <div class="sidebar-label">GÖREV MERKEZİ</div>
      <nav aria-label="Ana menü">
        <a
          v-for="item in primaryNav"
          :key="item.id"
          class="nav-link"
          :class="{ selected: activePage === item.id }"
          :href="`#${item.id}`"
          :aria-current="activePage === item.id ? 'page' : undefined"
          @click.prevent="setPage(item.id)"
        >
          <span>{{ item.symbol }}</span>
          <strong class="nav-text">{{ item.label }}</strong>
          <em v-if="navBadge(item.id) !== ''" class="nav-badge">{{ navBadge(item.id) }}</em>
        </a>
      </nav>

      <div class="sidebar-label sidebar-section-gap">YÖNETİM &amp; MİMARİ</div>
      <nav aria-label="Yönetim ve sistem menüsü">
        <a
          v-for="item in secondaryNav"
          :key="item.id"
          class="nav-link"
          :class="{ selected: activePage === item.id }"
          :href="`#${item.id}`"
          :aria-current="activePage === item.id ? 'page' : undefined"
          @click.prevent="setPage(item.id)"
        >
          <span>{{ item.symbol }}</span>
          <strong class="nav-text">{{ item.label }}</strong>
          <em v-if="navBadge(item.id) !== ''" class="nav-badge">{{ navBadge(item.id) }}</em>
        </a>
      </nav>

      <div class="sidebar-bottom">
        <span class="signal-dot"></span> Operasyon paneli
        <small v-if="loaded && role">Rol: {{ roleText[role] || role }}</small>
        <small v-else>PostgreSQL bağlantılı</small>
      </div>
    </aside>

    <main id="overview" class="content">
      <header class="topbar">
        <div class="breadcrumb">{{ currentMeta.group }} <span>/</span> {{ currentMeta.crumb }}</div>
        <div class="top-actions">
          <span v-if="loaded && role" class="role-badge" :class="role">{{ roleText[role] || role }}</span>
          <span v-if="loaded" class="updated">Son güncelleme: {{ formatTime(updatedAt) }}</span>
          <button v-if="loaded" class="ghost-button" type="button" :disabled="loading" @click="loadDashboard">{{ loading ? 'Yükleniyor…' : '↻ Yenile' }}</button>
          <button v-if="loaded" class="ghost-button" type="button" @click="lockDashboard">Çıkış</button>
        </div>
      </header>

      <nav class="mobile-nav" aria-label="Mobil sayfa menüsü">
        <button
          v-for="item in [...primaryNav, ...secondaryNav]"
          :key="`mobile-${item.id}`"
          type="button"
          class="pill-button"
          :class="{ active: activePage === item.id }"
          @click="setPage(item.id)"
        >
          {{ item.symbol }} {{ item.label }}
        </button>
      </nav>

      <section class="intro">
        <div>
          <div class="eyebrow"><span class="signal-dot"></span> {{ currentMeta.eyebrow }}</div>
          <h1>{{ currentMeta.title }}</h1>
          <p>{{ currentMeta.description }}</p>
        </div>
        <span class="date-pill">{{ formatTime(new Date()) }}</span>
      </section>

      <section v-if="!loaded" class="access-panel" aria-labelledby="access-title">
        <div class="access-icon">◇</div>
        <div>
          <div class="eyebrow">GÜVENLİ ERİŞİM</div>
          <h2 id="access-title">Operasyon verilerine bağlan</h2>
          <p>Size verilen izleyici, operatör veya yönetici anahtarını girin.</p>
        </div>
        <form class="access-form" @submit.prevent="loadDashboard">
          <label for="api-key">API erişim anahtarı</label>
          <div class="input-row">
            <input id="api-key" v-model="apiKey" type="password" autocomplete="off" placeholder="Erişim anahtarınız" required>
            <button type="submit" :disabled="loading">{{ loading ? 'Bağlanıyor…' : 'Panele bağlan →' }}</button>
          </div>
        </form>
      </section>
      <p v-if="error" class="error-message" role="alert">{{ error }}</p>

      <template v-if="loaded">
        <!-- 1. GENEL BAKIŞ (Mevcut panel korunur) -->
        <template v-if="activePage === 'overview'">
          <section class="metrics" aria-label="Operasyon özeti">
            <article class="metric"><div class="metric-label">AKTİF GÖREV <span>◎</span></div><strong>{{ activeMissions }}</strong><p>Toplam {{ missions.length }} görev</p></article>
            <article class="metric"><div class="metric-label">GÖREVDEKİ İHA <span>◇</span></div><strong>{{ activeDrones }}</strong><p>{{ readyDrones }} İHA göreve hazır</p></article>
            <article class="metric"><div class="metric-label">FİLO BOYUTU <span>◫</span></div><strong>{{ drones.length }}</strong><p>Kayıtlı hava aracı</p></article>
            <article class="metric alert-metric"><div class="metric-label">AÇIK UYARI <span>△</span></div><strong>{{ alerts.length }}</strong><p>{{ criticalAlerts }} kritik uyarı</p></article>
          </section>

          <WeatherCard :api="api" :api-key="apiKey" />

          <div class="main-grid">
            <section id="missions" class="panel missions-panel" aria-labelledby="missions-title">
              <div class="panel-heading">
                <div><span class="panel-kicker">OPERASYON AKIŞI</span><h2 id="missions-title">Görevler</h2></div>
                <div class="heading-end">
                  <span class="count-pill">{{ missions.length }} kayıt</span>
                  <button type="button" class="link-button" @click="setPage('missions')">Yönet →</button>
                </div>
              </div>
              <div v-if="missions.length" class="mission-list">
                <article
                  v-for="mission in missions"
                  :key="mission.id"
                  class="mission-row overview-clickable"
                  @click="openMission(mission.id)"
                >
                  <div class="mission-symbol">◎</div>
                  <div class="mission-main">
                    <h3>{{ mission.name }}</h3>
                    <p>Görev #{{ mission.id }} · {{ mission.drone_count }} İHA · {{ mission.waypoint_count }} rota noktası</p>
                  </div>
                  <div class="mission-end">
                    <span class="status" :class="mission.status">{{ statusText[mission.status] || mission.status }}</span>
                    <small>{{ formatTime(mission.created_at) }}</small>
                  </div>
                </article>
              </div>
              <p v-else class="empty-state">Henüz kayıtlı görev yok.</p>
            </section>

            <section id="alerts" class="panel alerts-panel" aria-labelledby="alerts-title">
              <div class="panel-heading">
                <div><span class="panel-kicker">DİKKAT GEREKTİRENLER</span><h2 id="alerts-title">Açık uyarılar</h2></div>
                <div class="heading-end">
                  <span class="count-pill">{{ alerts.length }} açık</span>
                  <button type="button" class="link-button" @click="setPage('alerts')">Tümü →</button>
                </div>
              </div>
              <div v-if="alerts.length" class="alert-list">
                <article
                  v-for="alert in alerts"
                  :key="alert.id"
                  class="alert-row overview-clickable"
                  :class="alert.severity"
                  @click="openAlert(alert.id)"
                >
                  <span class="alert-icon">!</span>
                  <div>
                    <div class="alert-top"><strong>{{ alert.drone_name }}</strong><span>{{ severityText[alert.severity] || alert.severity }}</span></div>
                    <p>{{ alert.message }}</p>
                    <small>{{ formatTime(alert.raised_at) }}</small>
                  </div>
                </article>
              </div>
              <p v-else class="empty-state">Açık uyarı yok. Sistem normal çalışıyor.</p>
            </section>
          </div>

          <section id="fleet" class="panel fleet-panel" aria-labelledby="fleet-title">
            <div class="panel-heading">
              <div><span class="panel-kicker">HAVA ARAÇLARI</span><h2 id="fleet-title">Filo durumu</h2></div>
              <div class="heading-end">
                <span class="count-pill">{{ drones.length }} İHA</span>
                <button type="button" class="link-button" @click="setPage('fleet')">Telemetri →</button>
              </div>
            </div>
            <div v-if="drones.length" class="table-wrap">
              <table>
                <thead><tr><th>HAVA ARACI</th><th>MODEL</th><th>DURUM</th><th>BATARYA</th><th>SON İRTİFA</th><th>SON SİNYAL</th></tr></thead>
                <tbody>
                  <tr v-for="drone in drones" :key="drone.id" class="clickable-tr" @click="openDrone(drone.id)">
                    <td><span class="drone-icon">◇</span><span class="drone-name">{{ drone.name }}<small>{{ drone.serial_number }}</small></span></td>
                    <td>{{ drone.model }}</td>
                    <td><span class="status" :class="fleetStatus(drone)">{{ statusText[fleetStatus(drone)] || fleetStatus(drone) }}</span></td>
                    <td><div class="battery"><span>{{ drone.battery_percent }}%</span><span class="battery-track"><i :style="{ width: `${drone.battery_percent}%` }" :class="{ low: drone.battery_percent < 20 }"></i></span></div></td>
                    <td>{{ drone.altitude_m == null ? '—' : `${drone.altitude_m} m` }}</td>
                    <td>{{ formatTime(drone.last_seen) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-else class="empty-state">Kayıtlı İHA yok.</p>
          </section>
        </template>

        <!-- 2. GÖREVLER -->
        <MissionsView
          v-else-if="activePage === 'missions'"
          :api="api"
          :api-key="apiKey"
          :role="role"
          :missions="missions"
          :drones="drones"
          :operators="operators"
          :selected-mission-id="selectedMissionId"
          @select-mission="selectedMissionId = $event"
          @refresh-all="loadDashboard"
        />

        <!-- 3. FİLO -->
        <FleetView
          v-else-if="activePage === 'fleet'"
          :api="api"
          :api-key="apiKey"
          :drones="drones"
          :selected-drone-id="selectedDroneId"
          @select-drone="selectedDroneId = $event"
          @open-mission="openMission"
        />

        <!-- 4. UYARILAR -->
        <AlertsView
          v-else-if="activePage === 'alerts'"
          :api="api"
          :api-key="apiKey"
          :role="role"
          :selected-alert-id="selectedAlertId"
          @select-alert="selectedAlertId = $event"
          @refresh-all="loadDashboard"
          @open-drone="openDrone"
          @open-mission="openMission"
        />

        <!-- 5. KULLANICILAR -->
        <UsersView
          v-else-if="activePage === 'users'"
          :api="api"
          :api-key="apiKey"
          :role="role"
        />

        <!-- 6. SİSTEM DURUMU (SOA) -->
        <SystemStatusView
          v-else-if="activePage === 'system'"
          :api="api"
          :api-key="apiKey"
        />

        <footer>ATLAS · UAV Mission Coordination <span>Veriler PostgreSQL ve SOA servisleri üzerinden sağlanır.</span></footer>
      </template>
    </main>
  </div>
</template>

<style>
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:#0b1423;color:#e9f0f8;font-family:Inter,Arial,sans-serif}
button,input,select{font:inherit}
button{cursor:pointer}
button:disabled{opacity:.55;cursor:not-allowed}
a{color:inherit;text-decoration:none}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.92em;color:#8ae9d8;background:#0e1d30;padding:2px 5px;border-radius:4px}

.shell{min-height:100vh;display:flex}
.sidebar{width:248px;flex:none;background:#0d192b;border-right:1px solid #23344b;padding:29px 15px;display:flex;flex-direction:column;position:sticky;top:0;height:100vh;overflow-y:auto}
.brand{display:flex;align-items:center;gap:11px;padding:0 13px 36px}
.brand-mark{font-size:34px;color:#5de2cb}
.brand strong{display:block;letter-spacing:.2em;font-size:19px}
.brand small{display:block;color:#6e91a7;letter-spacing:.19em;font-size:9px;margin-top:4px}
.sidebar-label{color:#67809b;font-size:10px;letter-spacing:.16em;padding:0 14px 11px;font-weight:700}
.sidebar-section-gap{margin-top:22px}
.sidebar nav{display:grid;gap:5px}
.nav-link{display:flex;align-items:center;gap:12px;padding:12px 14px;border-radius:9px;color:#97aabd;font-size:13px;transition:background .15s,color .15s}
.nav-link span{font-size:18px;width:20px;text-align:center;flex:none}
.nav-text{font-weight:500;flex:1;min-width:0}
.nav-badge{font-style:normal;font-size:10px;font-weight:700;padding:2px 7px;border-radius:12px;background:#182d43;color:#8eb8c8}
.nav-link:hover,.nav-link.selected{background:#18364a;color:#76e5d0}
.nav-link.selected .nav-badge{background:#1d4c56;color:#76e5d0}
.sidebar-bottom{margin-top:auto;padding:17px 12px 0;border-top:1px solid #26374d;font-size:12px;color:#c4d2df}
.sidebar-bottom small{display:block;margin:7px 0 0 18px;color:#71899e}
.signal-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#54d8ae;box-shadow:0 0 10px #54d8ae;margin-right:7px}

.content{flex:1;min-width:0;max-width:1600px;margin:0 auto;padding:0 34px 28px}
.topbar{height:70px;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #23344b;gap:12px}
.breadcrumb,.eyebrow,.panel-kicker{font-size:10px;font-weight:700;letter-spacing:.18em;color:#78adba}
.breadcrumb span{padding:0 11px;color:#557086}
.top-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.updated{font-size:11px;color:#8298a8}
.role-badge{font-size:10px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;padding:5px 10px;border-radius:20px;background:#1a3647;color:#8fd4e5;border:1px solid #2d5168}
.role-badge.admin{background:#2d2650;color:#c9c1ff;border-color:#4b4182}
.role-badge.operator{background:#15433b;color:#6be6be;border-color:#246b5e}
.mobile-nav{display:none;gap:8px;overflow-x:auto;padding:12px 0 2px}

.ghost-button{border:1px solid #334b60;background:#142238;color:#d3e3ef;border-radius:7px;padding:8px 12px;font-size:12px}
.ghost-button:hover:not(:disabled){border-color:#5fdac7}
.ghost-button.compact{padding:6px 10px;font-size:11px}
.ghost-button.danger{border-color:#6e3a42;color:#ffb4a9;background:#2b1b24}
.ghost-button.danger:hover:not(:disabled){border-color:#ff9aa3}
.primary-button{border:0;border-radius:7px;background:#57dcc2;color:#0b2530;font-weight:700;padding:9px 15px;font-size:12px;white-space:nowrap}
.primary-button:hover:not(:disabled){background:#70e8d0}
.link-button{border:0;background:transparent;color:#76e5d0;font-size:11px;font-weight:700;padding:4px 6px}
.link-button:hover{text-decoration:underline}

.intro{display:flex;justify-content:space-between;align-items:end;gap:20px;margin:34px 0 24px}
.intro h1{margin:10px 0;font-size:clamp(26px,3vw,37px);letter-spacing:-.035em}
.intro p{color:#91a8bb;margin:0;font-size:13px;max-width:760px}
.date-pill{border:1px solid #34485e;color:#a8c3d1;border-radius:7px;padding:10px 12px;font-size:11px;white-space:nowrap}

.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:15px}
.metric,.panel,.access-panel{background:#122136;border:1px solid #294056;border-radius:12px}
.metric{min-height:137px;padding:20px 21px}
.metric-label{display:flex;justify-content:space-between;color:#8ca4b8;font-size:10px;font-weight:700;letter-spacing:.13em}
.metric-label span{font-size:19px;color:#5bc8bc}
.metric strong{display:block;font-size:36px;line-height:1.1;margin:15px 0 4px}
.metric p{color:#8ca4b8;font-size:11px;margin:0}
.alert-metric .metric-label span{color:#f2aa69}

.main-grid{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(290px,1fr);gap:16px;margin:18px 0}
.split-grid{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1.25fr);gap:16px;align-items:start}
.fleet-split{grid-template-columns:minmax(0,1.05fr) minmax(0,1.35fr)}
.view-stack{display:grid;gap:16px;margin-bottom:20px}
.detail-stack{display:grid;gap:16px;min-width:0}

.panel{min-width:0}
.panel-heading{display:flex;justify-content:space-between;align-items:center;gap:15px;padding:20px 22px 16px;border-bottom:1px solid #273a50;flex-wrap:wrap}
.panel-heading h2{font-size:18px;margin:5px 0 0}
.heading-end,.badge-group{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.panel-body{padding:18px 22px}
.count-pill{white-space:nowrap;color:#91b2c0;background:#1d3548;border-radius:20px;padding:6px 10px;font-size:10px;font-weight:600}
.count-pill.pill-ok{background:#17483f;color:#65e2b9}
.count-pill.pill-warn{background:#493623;color:#f0b77b}

.mission-row{display:flex;gap:13px;align-items:center;padding:17px 21px;border-bottom:1px solid #21354a;width:100%;background:transparent;border-left:0;border-right:0;border-top:0;color:inherit;text-align:left}
.mission-row:last-child,.alert-row:last-child{border-bottom:0}
.overview-clickable,.clickable-tr,.selectable-row{cursor:pointer;transition:background .15s}
.overview-clickable:hover,.clickable-tr:hover,.selectable-row:hover{background:#172b44}
.selectable-row.selected,.clickable-tr.selected{background:#19344c}
.mission-symbol,.drone-icon{display:inline-grid;place-items:center;background:#1c4652;color:#6ee8d1;border-radius:9px;width:35px;height:35px;font-size:22px;flex:none}
.mission-main{flex:1;min-width:0}
.mission-main h3{font-size:13px;margin:0 0 7px}
.mission-main p,.mission-end small,.alert-row small{font-size:10px;color:#8199ad;margin:0}
.mission-end{text-align:right;display:grid;justify-items:end;gap:9px}

.status{display:inline-block;font-size:10px;font-weight:700;padding:6px 9px;border-radius:20px;color:#a8d7e5;background:#1e3c4b;white-space:nowrap}
.status.active{color:#65e2b9;background:#17483f}
.status.idle,.status.completed{color:#8fd4e5;background:#174450}
.status.maintenance,.status.cancelled,.status.disconnected{color:#f0b77b;background:#493623}
.status.planned{color:#b9b1f5;background:#342e56}

.alert-row{display:flex;gap:12px;padding:17px 20px;border-bottom:1px solid #21354a;width:100%;background:transparent;border-left:0;border-right:0;border-top:0;color:inherit;text-align:left}
.alert-icon{display:grid;place-items:center;background:#51412b;color:#ffc17d;border-radius:50%;height:25px;width:25px;font-weight:700;flex:none}
.alert-row.critical .alert-icon{background:#5d2d35;color:#ff9aa3}
.alert-row>div{min-width:0;flex:1}
.alert-top{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:11px;flex-wrap:wrap}
.alert-top span{color:#eab177}
.alert-row.critical .alert-top span{color:#ff9aa3}
.alert-row p{font-size:11px;color:#acbecb;margin:8px 0}

.fleet-panel{margin-bottom:20px}
.table-wrap{overflow-x:auto}
.max-scroll{max-height:360px;overflow-y:auto}
table{width:100%;border-collapse:collapse;text-align:left;min-width:720px}
.compact-table{min-width:520px}
th{font-size:10px;color:#7790a5;letter-spacing:.1em;font-weight:700;padding:14px 18px;background:#15263b;position:sticky;top:0}
td{border-top:1px solid #263a4e;padding:13px 18px;color:#b6c9d6;font-size:12px}
td:first-child{display:flex;align-items:center;gap:10px}
.compact-table td:first-child{display:table-cell}
.compact-table tr td:first-child .drone-icon{vertical-align:middle;margin-right:8px}
.drone-icon{width:30px;height:30px;font-size:18px}
.drone-name{color:#e4edf5;font-weight:700;display:inline-block;vertical-align:middle}
.drone-name small{display:block;color:#7892a6;font-weight:400;margin-top:3px}

.battery{display:flex;align-items:center;gap:8px}
.battery-track{display:inline-block;width:50px;height:5px;border-radius:5px;background:#294252}
.battery-track i{display:block;height:100%;border-radius:5px;background:#56d9b5}
.battery-track i.low{background:#f3a46f}
.empty-state{padding:25px 21px;color:#8fa9bb;font-size:12px;margin:0}

.toolbar-row{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.filter-group{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.filter-tabs{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.toolbar-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.pill-button{border:1px solid #2b4258;background:#122136;color:#9ab2c4;border-radius:20px;padding:7px 12px;font-size:11px;font-weight:600;white-space:nowrap}
.pill-button:hover{border-color:#57dcc2;color:#d6edf2}
.pill-button.active{background:#183b4d;border-color:#57dcc2;color:#76e5d0}
.search-input,.compact-select,.field input,.field select{border:1px solid #355066;background:#0c1929;color:#e9f0f8;border-radius:7px;padding:8px 11px;font-size:12px}
.search-input{min-width:220px}
.compact-select{padding:6px 9px;font-size:11px}

.form-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.field{display:grid;gap:6px;min-width:0}
.field label{font-size:11px;color:#a9c0d1;font-weight:600}
.field-full{grid-column:1 / -1}
.form-actions{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.waypoint-editor-list{display:grid;gap:8px;margin-top:8px}
.waypoint-editor-row{display:grid;grid-template-columns:44px repeat(3,minmax(0,1fr)) auto;gap:8px;align-items:center}
.seq-badge{font-size:11px;font-weight:700;color:#76e5d0;text-align:center}

.detail-sections{display:grid;gap:16px}
.kv-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.kv-item{background:#0e1b2d;border:1px solid #22364c;border-radius:9px;padding:11px 13px;display:grid;gap:5px}
.kv-item span{font-size:10px;letter-spacing:.1em;text-transform:uppercase;color:#7d98ad;font-weight:700}
.kv-item strong{font-size:12px;color:#e4edf5;word-break:break-word}
.action-bar{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.secondary-links{padding-top:4px;border-top:1px solid #21354a}
.sub-card{background:#0e1b2d;border:1px solid #22364c;border-radius:10px;padding:14px 15px;display:grid;gap:10px}
.sub-card h3{font-size:14px;margin:2px 0 0}
.subhead-row{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.inline-form{display:grid;grid-template-columns:repeat(2,minmax(0,1fr)) auto;gap:10px;align-items:end}
.mini-list{display:grid;gap:8px}
.mini-row{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:8px 10px;background:#122237;border:1px solid #203449;border-radius:8px}
.mini-row strong{display:block;font-size:12px;color:#e6eff7}
.mini-row small{display:block;font-size:10px;color:#829cb0;margin-top:2px}
.mini-row-end{display:grid;justify-items:end;gap:4px}

.timeline{display:grid;gap:10px}
.timeline-row{display:flex;gap:12px;align-items:flex-start;padding:10px 12px;background:#0e1b2d;border:1px solid #22364c;border-radius:9px}
.timeline-dot{width:9px;height:9px;border-radius:50%;background:#5de2cb;margin-top:5px;flex:none;box-shadow:0 0 8px #5de2cb}
.timeline-content{flex:1;min-width:0;display:grid;gap:7px}
.timeline-top{display:flex;justify-content:space-between;gap:10px;font-size:12px;flex-wrap:wrap}
.timeline-top small{color:#8199ad;font-size:10px}
.transition-line{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.arrow{color:#78adba;font-weight:700}

.conn-pill,.health-badge{display:inline-flex;align-items:center;gap:6px;font-size:10px;font-weight:700;padding:5px 9px;border-radius:20px;white-space:nowrap}
.conn-pill i,.health-badge i{width:7px;height:7px;border-radius:50%;display:inline-block}
.conn-pill.online,.health-badge.online{background:#17483f;color:#65e2b9}
.conn-pill.online i,.health-badge.online i{background:#54d8ae;box-shadow:0 0 8px #54d8ae}
.conn-pill.degraded,.health-badge.degraded{background:#493623;color:#f0b77b}
.conn-pill.degraded i,.health-badge.degraded i{background:#f0b77b}
.conn-pill.offline,.health-badge.offline{background:#47242b;color:#ff9aa3}
.conn-pill.offline i,.health-badge.offline i{background:#ff9aa3}
.conn-pill.neutral{background:#1e3044;color:#93adbf}
.conn-pill.neutral i{background:#7e98ac}

.sparkline-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.sparkline{width:100%;height:76px;background:#0a1524;border-radius:6px;border:1px solid #1e3146}
.alert-detail-message{margin:4px 0 0;font-size:13px;line-height:1.55;color:#dbe8f2}

.restricted-body{display:flex;gap:18px;align-items:flex-start;padding:28px 24px}
.restricted-icon{font-size:40px;color:#b9b1f5;line-height:1}
.restricted-body h2{margin:8px 0 10px;font-size:20px}
.restricted-body p{margin:0 0 10px;font-size:13px;color:#a5bacb;line-height:1.55}

.soa-banner-text p{margin:6px 0 0}
.soa-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;padding:18px 22px}
.soa-card{background:#0e1b2d;border:1px solid #243950;border-radius:10px;padding:16px;display:grid;gap:11px;align-content:start}
.soa-card.online{border-color:#265b53}
.soa-card.degraded{border-color:#684f30}
.soa-card-top{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}
.soa-card h3{margin:5px 0 0;font-size:14px}
.protocol-row{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.protocol-tag{font-size:10px;font-weight:700;padding:4px 8px;border-radius:6px;background:#173248;color:#8fd4e5}
.latency-tag{font-size:10px;color:#84a0b5}
.soa-detail{margin:0;font-size:12px;color:#b4c7d6;line-height:1.45}
.soa-meta{margin:0;display:grid;gap:6px;border-top:1px solid #1e3146;padding-top:10px}
.soa-meta>div{display:grid;grid-template-columns:92px 1fr;gap:8px;font-size:11px}
.soa-meta dt{color:#7892a8}
.soa-meta dd{margin:0;color:#cfe0ec;word-break:break-word}

.flow-list{display:grid;gap:14px;padding:18px 22px}
.flow-card{background:#0e1b2d;border:1px solid #243950;border-radius:10px;padding:16px;display:grid;gap:12px}
.flow-header{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
.flow-header h3{margin:0;font-size:15px}
.flow-subtitle{margin:4px 0 0;font-size:11px;color:#809bb0}
.flow-pipeline{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.flow-node{background:#13253b;border:1px solid #2b455e;border-radius:9px;padding:10px 12px;min-width:165px;flex:1;display:grid;gap:4px}
.flow-node.online{border-color:#2b6e62}
.flow-node.degraded{border-color:#705531}
.flow-node.error-branch{border-style:dashed;border-color:#7d444d;background:#221822}
.flow-node-top{display:flex;align-items:center;gap:7px;font-size:12px}
.flow-node small{font-size:10px;color:#8fb0c4}
.node-dot{width:8px;height:8px;border-radius:50%;flex:none}
.node-dot.online{background:#54d8ae;box-shadow:0 0 8px #54d8ae}
.node-dot.degraded{background:#f0b77b}
.node-dot.offline{background:#ff9aa3}
.flow-arrow{font-size:18px;color:#5de2cb;font-weight:700;flex:none}
.flow-description{margin:0;font-size:12px;color:#9fb6c8;line-height:1.5}

.feedback-banner,.info-banner{padding:12px 16px;border-radius:8px;font-size:12px;margin:0;line-height:1.5}
.feedback-banner.success{background:#143b35;border:1px solid #2b7a6b;color:#8ff0d1}
.feedback-banner.error{background:#42272c;border:1px solid #76434a;color:#ffb4a9}
.info-banner{background:#12283d;border:1px solid #284b66;color:#b8d3e4}
.info-banner p{margin:6px 0 0}
.compact-banner{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.muted-note,.role-hint{font-size:11px;color:#849db1;margin:0}

.access-panel{max-width:730px;padding:30px;display:grid;grid-template-columns:56px 1fr;gap:16px;margin-top:42px}
.access-icon{font-size:38px;color:#6ee8d1}
.access-panel h2{font-size:21px;margin:7px 0}
.access-panel p{color:#95aabd;font-size:13px}
.access-form{grid-column:2;display:grid;gap:9px;margin-top:8px}
.access-form label{font-size:11px;color:#b8ccda}
.input-row{display:flex;gap:8px}
.input-row input{min-width:0;flex:1;border:1px solid #39556a;background:#0c1929;color:#e9f0f8;border-radius:7px;padding:11px 12px}
.input-row button{border:0;border-radius:7px;background:#57dcc2;color:#0b2530;font-weight:700;padding:11px 17px;white-space:nowrap}
.error-message{max-width:730px;color:#ffb4a9;background:#42272c;border:1px solid #76434a;padding:12px 16px;border-radius:8px;font-size:12px}

footer{display:flex;justify-content:space-between;gap:12px;color:#68849a;font-size:10px;padding:10px 0 0}
footer span{color:#5e798e}
:focus-visible{outline:2px solid #63e4ce;outline-offset:3px}

@media(max-width:1200px){
  .soa-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
  .split-grid,.fleet-split{grid-template-columns:1fr}
}
@media(max-width:1000px){
  .metrics{grid-template-columns:repeat(2,1fr)}
  .main-grid{grid-template-columns:1fr}
  .inline-form{grid-template-columns:1fr}
}
@media(max-width:720px){
  .shell{display:block}
  .sidebar{width:auto;height:auto;position:static;padding:14px 18px}
  .brand{padding:0}
  .sidebar-label,.sidebar nav,.sidebar-bottom{display:none}
  .mobile-nav{display:flex}
  .content{padding:0 18px 24px}
  .topbar{height:auto;min-height:54px;padding:10px 0}
  .updated{display:none}
  .intro{align-items:start;margin:20px 0;flex-direction:column}
  .metrics{gap:10px}
  .metric{padding:16px;min-height:120px}
  .metric strong{font-size:29px}
  .soa-grid,.form-grid,.kv-grid,.sparkline-grid{grid-template-columns:1fr}
  .waypoint-editor-row{grid-template-columns:1fr 1fr}
  .access-panel{grid-template-columns:1fr;padding:21px}
  .access-icon{display:none}
  .access-form{grid-column:1}
  .input-row{flex-direction:column}
  .input-row button{width:100%}
  .mission-row{padding:15px;gap:9px}
  .mission-end{max-width:110px}
  .search-input{min-width:0;width:100%}
  .flow-arrow{display:none}
  footer{display:block}
  footer span{display:block;margin-top:5px}
}
@media(max-width:390px){
  .metrics{grid-template-columns:1fr 1fr}
  .metric-label{font-size:9px}
  .metric p{font-size:10px}
}
</style>
