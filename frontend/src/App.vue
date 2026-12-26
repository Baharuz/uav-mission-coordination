<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import axios from 'axios'
import MissionsView from './components/MissionsView.vue'
import FleetView from './components/FleetView.vue'
import AlertsView from './components/AlertsView.vue'
import UsersView from './components/UsersView.vue'
import SystemStatusView from './components/SystemStatusView.vue'
import WeatherCard from './components/WeatherCard.vue'
import {
  fleetStatus,
  formatClock,
  formatCoord,
  formatElapsedSince,
  formatTime,
  haversineKm,
  roleDescription,
  roleText,
  severityText,
  statusText
} from './utils/format'

const api = import.meta.env.VITE_API_URL || 'http://localhost:3000'
const apiKey = ref('')
const showApiKey = ref(false)
const role = ref('')
const drones = ref([])
const missions = ref([])
const alerts = ref([])
const operators = ref([])
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const updatedAt = ref(null)
const nowMs = ref(Date.now())

const weatherState = ref({ coordinates: null, label: 'Manisa (Merkez)', weather: null })
const weatherTarget = ref(null)

let fleetPoll
let clockTick
let fleetRequest

const validPages = ['overview', 'missions', 'fleet', 'alerts', 'users', 'system']
const activePage = ref('overview')
const selectedMissionId = ref(null)
const selectedDroneId = ref(null)
const selectedAlertId = ref(null)

const primaryNav = [
  { id: 'overview', label: 'Genel bakış' },
  { id: 'missions', label: 'Görevler' },
  { id: 'fleet', label: 'Filo' },
  { id: 'alerts', label: 'Uyarılar' }
]

const secondaryNav = [
  { id: 'system', label: 'Sistem durumu' },
  { id: 'users', label: 'Kullanıcılar' }
]

const pageMeta = {
  overview: {
    title: 'Genel bakış',
    description: 'İHA filosu, görevler, uyarılar ve uçuş uygunluğu tek ekranda.'
  },
  missions: {
    title: 'Görevler',
    description: 'Görev planlama, İHA atama, preflight hava kontrolü ve durum geçmişi.'
  },
  fleet: {
    title: 'Filo',
    description: 'Hava aracı bağlantı durumu, yerel NED konumu ve zaman serisi telemetri kayıtları.'
  },
  alerts: {
    title: 'Uyarılar',
    description: 'Şiddet ve durum bazlı filtreleme, olay detayı ve çözüm takibi.'
  },
  users: {
    title: 'Kullanıcılar',
    description: 'Yönetici yetkisiyle PostgreSQL v_users_masked görünümündeki maskeli kayıtlar.'
  },
  system: {
    title: 'Sistem durumu',
    description: 'REST, gRPC, SOAP/WSDL, UDDI, RabbitMQ ve Apache Camel ESB servis sağlığı.'
  }
}

const currentMeta = computed(() => pageMeta[activePage.value] || pageMeta.overview)
const activeDrones = computed(() => drones.value.filter(drone => drone.connected !== false && drone.status === 'active').length)
const activeMissions = computed(() => missions.value.filter(mission => mission.status === 'active').length)
const readyDrones = computed(() => drones.value.filter(drone => drone.connected !== false && drone.available).length)
const criticalAlerts = computed(() => alerts.value.filter(alert => alert.severity === 'critical').length)
const fleetReadyPercent = computed(() =>
  drones.value.length ? Math.round((readyDrones.value / drones.value.length) * 100) : 0
)

// Freshness: stale if dashboard refresh > 2 min ago OR newest drone telemetry > 10 min ago
const dataFreshness = computed(() => {
  if (!updatedAt.value) return { stale: false, label: '' }
  const refreshAgeMs = Math.max(0, nowMs.value - updatedAt.value.getTime())
  const telemetryTimestamps = drones.value
    .map(d => Date.parse(d.last_seen || d.measurement_timestamp))
    .filter(Number.isFinite)
  const newestTelemetry = telemetryTimestamps.length ? Math.max(...telemetryTimestamps) : null
  const telemetryAgeMs = newestTelemetry ? Math.max(0, nowMs.value - newestTelemetry) : 0
  const stale = refreshAgeMs > 2 * 60 * 1000 || (newestTelemetry != null && telemetryAgeMs > 10 * 60 * 1000)
  return {
    stale,
    clock: formatClock(updatedAt.value)
  }
})

// Primary UAV with valid GPS for location mismatch check
const referenceDrone = computed(() => {
  const withCoords = drones.value.filter(d =>
    d.latitude != null && d.longitude != null &&
    Number.isFinite(Number(d.latitude)) && Number.isFinite(Number(d.longitude))
  )
  if (!withCoords.length) return null
  return withCoords.find(d => d.status === 'active' || d.active_mission_id) || withCoords[0]
})

const locationMismatch = computed(() => {
  const drone = referenceDrone.value
  const coords = weatherState.value?.coordinates
  if (!drone || !coords) return null
  const distKm = haversineKm(coords.latitude, coords.longitude, drone.latitude, drone.longitude)
  if (distKm == null || distKm <= 25) return null
  return {
    droneId: drone.id,
    droneName: drone.name,
    lat: Number(drone.latitude),
    lon: Number(drone.longitude),
    distanceKm: Math.round(distKm),
    weatherLabel: weatherState.value.label || 'seçili bölge'
  }
})

// Smart "Dikkat gerektirenler" diagnostics (inspired by prototype)
const attentionItems = computed(() => {
  const items = []

  // 1. Stale or grounded active missions
  const activeList = missions.value.filter(m => m.status === 'active')
  for (const mission of activeList) {
    const linkedDrone = drones.value.find(d => Number(d.active_mission_id) === Number(mission.id)) ||
      (activeList.length === 1 ? drones.value.find(d => d.status === 'active') : null)
    const startedMs = Date.parse(mission.started_at || mission.created_at)
    const ageMs = Number.isFinite(startedMs) ? Math.max(0, nowMs.value - startedMs) : 0
    const isLongRunning = ageMs >= 24 * 60 * 60 * 1000
    const isGrounded = linkedDrone && (
      linkedDrone.connected === false ||
      linkedDrone.in_air === false ||
      (linkedDrone.altitude_m != null && Number(linkedDrone.altitude_m) <= 0.5)
    )

    if (isLongRunning || isGrounded) {
      const elapsed = formatElapsedSince(mission.started_at || mission.created_at, nowMs.value)
      const dronePrefix = linkedDrone
        ? `${linkedDrone.name} ${linkedDrone.connected === false ? 'bağlantısı kesik' : isGrounded ? 'yerde' : 'görevde'}`
        : `Görev #${mission.id}`
      items.push({
        id: `mission-${mission.id}`,
        severity: 'warning',
        lead: `${dronePrefix}, görevi ${elapsed || 'uzun süredir'} “Aktif”.`,
        detail: mission.name,
        actionLabel: 'Görevi incele →',
        action: () => openMission(mission.id)
      })
    }
  }

  // 2. Weather vs UAV location mismatch
  if (locationMismatch.value) {
    const mm = locationMismatch.value
    items.push({
      id: 'weather-mismatch',
      severity: 'warning',
      lead: 'Konum uyuşmazlığı:',
      detail: `hava durumu ${mm.weatherLabel} için, İHA konumu ${formatCoord(mm.lat, mm.lon, 3)}.`,
      actionLabel: 'İHA konumunu kullan',
      action: () => useDroneWeatherLocation()
    })
  }

  // 3. Critical open alerts
  for (const alert of alerts.value.filter(a => a.severity === 'critical').slice(0, 2)) {
    items.push({
      id: `alert-${alert.id}`,
      severity: 'critical',
      lead: `Kritik uyarı · ${alert.drone_name}:`,
      detail: alert.message,
      actionLabel: 'Uyarıyı incele →',
      action: () => openAlert(alert.id)
    })
  }

  // 4. Critically low battery drones
  for (const drone of drones.value.filter(d => Number(d.battery_percent) < 20)) {
    items.push({
      id: `battery-${drone.id}`,
      severity: 'critical',
      lead: `Düşük batarya · ${drone.name}:`,
      detail: `Pil düzeyi %${drone.battery_percent}. Görev öncesi şarj önerilir.`,
      actionLabel: 'İHA’yı incele →',
      action: () => openDrone(drone.id)
    })
  }

  return items
})

function useDroneWeatherLocation() {
  if (!locationMismatch.value) return
  const mm = locationMismatch.value
  weatherTarget.value = {
    lat: mm.lat,
    lon: mm.lon,
    label: `${mm.droneName} konumu (${mm.lat.toFixed(3)}, ${mm.lon.toFixed(3)})`,
    nonce: Date.now()
  }
}

function onWeatherLoaded(payload) {
  weatherState.value = payload || { coordinates: null, label: '', weather: null }
}

function navBadge(id) {
  if (!loaded.value) return ''
  if (id === 'missions') return missions.value.length
  if (id === 'fleet') return drones.value.length
  if (id === 'alerts') return alerts.value.length
  if (id === 'users') return role.value === 'admin' ? 'ADMIN' : ''
  return ''
}

function batteryClass(percent) {
  const value = Number(percent)
  if (value < 20) return 'low'
  if (value < 45) return 'mid'
  return ''
}

function setPage(pageId) {
  if (!validPages.includes(pageId)) return
  activePage.value = pageId
  if (window.location.hash !== `#${pageId}`) {
    window.history.replaceState(null, '', `#${pageId}`)
  }
  window.scrollTo({ top: 0, behavior: 'instant' })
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
    nowMs.value = Date.now()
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
      headers: { 'x-api-key': apiKey.value.trim() },
      signal: request.signal,
      timeout: 5000
    })
    if (!request.signal.aborted && !loading.value) {
      drones.value = data
      updatedAt.value = new Date()
    }
  } catch (requestError) {
    if (!request.signal.aborted && requestError.response?.status === 401) lockDashboard()
  } finally {
    fleetRequest = null
  }
}

function lockDashboard() {
  fleetRequest?.abort()
  apiKey.value = ''
  showApiKey.value = false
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
  clockTick = window.setInterval(() => { nowMs.value = Date.now() }, 15000)
  window.addEventListener('hashchange', syncFromHash)
})

onUnmounted(() => {
  window.clearInterval(fleetPoll)
  window.clearInterval(clockTick)
  fleetRequest?.abort()
  window.removeEventListener('hashchange', syncFromHash)
})
</script>

<template>
  <div class="shell">
    <aside class="sidebar">
      <div class="brand">
        <span class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <polygon points="12 2 22 12 12 22 2 12 12 2" />
            <circle cx="12" cy="12" r="2.5" fill="currentColor" stroke="none" />
          </svg>
        </span>
        <div>
          <strong>ATLAS</strong>
          <small>UAV OPERATIONS</small>
        </div>
      </div>

      <div class="sidebar-label">Operasyon</div>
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
          <span class="nav-icon" aria-hidden="true">
            <svg v-if="item.id === 'overview'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" />
              <rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" />
            </svg>
            <svg v-else-if="item.id === 'missions'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="9" /><polygon points="10 8 16 12 10 16 10 8" />
            </svg>
            <svg v-else-if="item.id === 'fleet'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 2 4.5 20.29l.71.71L12 18l6.79 3 .71-.71z" />
            </svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
              <line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
            </svg>
          </span>
          <strong class="nav-text">{{ item.label }}</strong>
          <em
            v-if="navBadge(item.id) !== ''"
            class="nav-badge"
            :class="{ 'alert-hot': item.id === 'alerts' && alerts.length > 0 }"
          >
            {{ navBadge(item.id) }}
          </em>
        </a>
      </nav>

      <div class="sidebar-label">Sistem &amp; Yönetim</div>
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
          <span class="nav-icon" aria-hidden="true">
            <svg v-if="item.id === 'system'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
            </svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" />
              <path d="M23 21v-2a4 4 0 0 0-3-3.87" /><path d="M16 3.13a4 4 0 0 1 0 7.75" />
            </svg>
          </span>
          <strong class="nav-text">{{ item.label }}</strong>
          <em v-if="navBadge(item.id) !== ''" class="nav-badge">{{ navBadge(item.id) }}</em>
        </a>
      </nav>

      <div class="sidebar-bottom">
        <div class="sidebar-role-card">
          <div class="sidebar-role-top">
            <span class="signal-dot" :class="{ amber: loaded && dataFreshness.stale }"></span>
            <span>{{ loaded ? (roleText[role] || 'Bağlı') : 'Oturum bekleniyor' }}</span>
          </div>
          <small v-if="loaded && role">Rol: {{ roleDescription[role] || role }}</small>
          <small v-else>PostgreSQL + SOA bağlantılı</small>
        </div>
      </div>
    </aside>

    <main id="overview" class="content">
      <header class="page-header">
        <div class="page-header-title">
          <h1>{{ currentMeta.title }}</h1>
          <p class="page-header-sub">{{ currentMeta.description }}</p>
        </div>

        <div v-if="loaded" class="top-actions">
          <span class="freshness-pill" :class="dataFreshness.stale ? 'stale' : 'live'">
            <svg v-if="dataFreshness.stale" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
              <line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
            </svg>
            <span v-else class="signal-dot"></span>
            <template v-if="dataFreshness.stale">
              Veri eski · son güncelleme {{ dataFreshness.clock }}
            </template>
            <template v-else>
              Canlı · son güncelleme {{ dataFreshness.clock }}
            </template>
          </span>

          <span v-if="role" class="role-badge" :class="role">{{ roleText[role] || role }}</span>

          <button class="ghost-button" type="button" :disabled="loading" @click="loadDashboard">
            {{ loading ? 'Yenileniyor…' : '↻ Yenile' }}
          </button>

          <button class="ghost-button" type="button" @click="lockDashboard">Çıkış</button>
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
          {{ item.label }}
        </button>
      </nav>

      <!-- Login / API Key Gate -->
      <div v-if="!loaded" class="access-wrap">
        <section class="access-panel" aria-labelledby="access-title">
          <div class="access-head">
            <div class="access-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                <path d="M7 11V7a5 5 0 0 1 10 0v4" />
              </svg>
            </div>
            <div>
              <div class="eyebrow">GÜVENLİ ERİŞİM</div>
              <h2 id="access-title">Operasyon verilerine bağlan</h2>
              <p>Rol ayrımı uygulanmış API erişim anahtarınızı girerek ATLAS panelini açın.</p>
            </div>
          </div>

          <form class="access-form" @submit.prevent="loadDashboard">
            <label for="api-key">API erişim anahtarı</label>
            <div class="input-row">
              <div class="key-input-wrap">
                <input
                  id="api-key"
                  v-model="apiKey"
                  :type="showApiKey ? 'text' : 'password'"
                  autocomplete="off"
                  placeholder="İzleyici, operatör veya yönetici anahtarınız"
                  required
                >
                <button
                  type="button"
                  class="key-toggle"
                  :aria-label="showApiKey ? 'Anahtarı gizle' : 'Anahtarı göster'"
                  @click="showApiKey = !showApiKey"
                >
                  <svg v-if="showApiKey" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94" />
                    <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19" />
                    <line x1="1" y1="1" x2="23" y2="23" />
                  </svg>
                  <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                </button>
              </div>
              <button type="submit" class="primary-button" :disabled="loading">
                {{ loading ? 'Bağlanıyor…' : 'Panele bağlan →' }}
              </button>
            </div>
          </form>

          <p v-if="error" class="error-message" role="alert">{{ error }}</p>

          <div class="access-roles">
            <div class="access-role-chip">
              <strong>İzleyici</strong>
              <small>Salt okunur izleme &amp; hava</small>
            </div>
            <div class="access-role-chip">
              <strong>Operatör</strong>
              <small>Görev yönetimi &amp; İHA atama</small>
            </div>
            <div class="access-role-chip">
              <strong>Yönetici</strong>
              <small>Tüm yetkiler &amp; maskeli kullanıcılar</small>
            </div>
          </div>
        </section>
      </div>

      <template v-if="loaded">
        <p v-if="error" class="error-message" role="alert">{{ error }}</p>

        <!-- 1. GENEL BAKIŞ -->
        <template v-if="activePage === 'overview'">
          <!-- Dikkat Gerektirenler (Dynamic Diagnostics Banner) -->
          <section
            v-if="attentionItems.length"
            class="attention-banner"
            aria-labelledby="attention-heading"
          >
            <div class="attention-header">
              <h2 id="attention-heading" class="attention-title">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
                  <line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
                </svg>
                Dikkat gerektirenler
              </h2>
              <span class="attention-count">{{ attentionItems.length }} durum</span>
            </div>

            <div class="attention-list">
              <div
                v-for="item in attentionItems"
                :key="item.id"
                class="attention-item"
                :class="item.severity"
              >
                <div class="attention-item-body">
                  <span class="attention-dot" aria-hidden="true"></span>
                  <div class="attention-item-text">
                    <strong>{{ item.lead }}</strong>
                    <span>{{ item.detail }}</span>
                  </div>
                </div>
                <button type="button" class="amber-button" @click="item.action()">
                  {{ item.actionLabel }}
                </button>
              </div>
            </div>
          </section>

          <!-- Interactive 4-Tile KPI Strip -->
          <section class="kpi-strip" aria-label="Operasyon özeti">
            <button type="button" class="kpi-tile clickable tone-teal" @click="setPage('missions')">
              <span class="kpi-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                  <circle cx="12" cy="12" r="9" /><polygon points="10 8 16 12 10 16 10 8" />
                </svg>
              </span>
              <div class="kpi-body">
                <div class="kpi-value-row">
                  <strong>{{ activeMissions }}</strong>
                  <span class="kpi-label">aktif görev</span>
                </div>
                <span class="kpi-sub">Toplam {{ missions.length }} kayıtlı görev</span>
              </div>
            </button>

            <button type="button" class="kpi-tile clickable tone-sky" @click="setPage('fleet')">
              <span class="kpi-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M12 2 4.5 20.29l.71.71L12 18l6.79 3 .71-.71z" />
                </svg>
              </span>
              <div class="kpi-body">
                <div class="kpi-value-row">
                  <strong>{{ drones.length }}</strong>
                  <span class="kpi-label">kayıtlı İHA</span>
                </div>
                <span class="kpi-sub">{{ activeDrones }} araç aktif görevde</span>
              </div>
            </button>

            <button type="button" class="kpi-tile clickable tone-indigo" @click="setPage('fleet')">
              <span class="kpi-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" /><polyline points="22 4 12 14.01 9 11.01" />
                </svg>
              </span>
              <div class="kpi-body">
                <div class="kpi-value-row">
                  <strong>{{ readyDrones }}</strong>
                  <span class="kpi-label">göreve hazır</span>
                </div>
                <span class="kpi-sub">Filo müsaitliği %{{ fleetReadyPercent }}</span>
              </div>
            </button>

            <button
              type="button"
              class="kpi-tile clickable"
              :class="criticalAlerts > 0 ? 'tone-rose' : alerts.length > 0 ? 'tone-amber' : 'tone-emerald'"
              @click="setPage('alerts')"
            >
              <span class="kpi-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" /><path d="M13.73 21a2 2 0 0 1-3.46 0" />
                </svg>
              </span>
              <div class="kpi-body">
                <div class="kpi-value-row">
                  <strong>{{ alerts.length }}</strong>
                  <span class="kpi-label">açık uyarı</span>
                </div>
                <span class="kpi-sub">{{ criticalAlerts > 0 ? `${criticalAlerts} kritik seviye` : 'Kritik uyarı yok' }}</span>
              </div>
            </button>
          </section>

          <!-- Flight Suitability / Weather -->
          <WeatherCard
            :api="api"
            :api-key="apiKey"
            :location-mismatch="locationMismatch"
            :external-target="weatherTarget"
            @weather-loaded="onWeatherLoaded"
            @use-drone-location="useDroneWeatherLocation"
          />

          <!-- Missions & Open Alerts Grid -->
          <div class="main-grid">
            <section id="missions" class="panel missions-panel" aria-labelledby="missions-title">
              <div class="panel-heading">
                <div>
                  <span class="panel-kicker">OPERASYON AKIŞI</span>
                  <h2 id="missions-title">Görevler</h2>
                </div>
                <div class="heading-end">
                  <span class="count-pill">{{ missions.length }} kayıt</span>
                  <button type="button" class="link-button" @click="setPage('missions')">Yönet →</button>
                </div>
              </div>
              <div v-if="missions.length" class="mission-list">
                <article
                  v-for="mission in missions.slice(0, 6)"
                  :key="mission.id"
                  class="mission-row overview-clickable"
                  @click="openMission(mission.id)"
                >
                  <div class="mission-symbol" :class="mission.status">◎</div>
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
                <div>
                  <span class="panel-kicker">OLAY MERKEZİ</span>
                  <h2 id="alerts-title">Açık uyarılar</h2>
                </div>
                <div class="heading-end">
                  <span class="count-pill" :class="alerts.length ? 'pill-warn' : 'pill-ok'">
                    {{ alerts.length }} açık
                  </span>
                  <button type="button" class="link-button" @click="setPage('alerts')">Tümü →</button>
                </div>
              </div>
              <div v-if="alerts.length" class="alert-list">
                <article
                  v-for="alert in alerts.slice(0, 5)"
                  :key="alert.id"
                  class="alert-row overview-clickable"
                  :class="alert.severity"
                  @click="openAlert(alert.id)"
                >
                  <span class="alert-icon">!</span>
                  <div>
                    <div class="alert-top">
                      <strong>{{ alert.drone_name }}</strong>
                      <span>{{ severityText[alert.severity] || alert.severity }}</span>
                    </div>
                    <p>{{ alert.message }}</p>
                    <small>{{ formatTime(alert.raised_at) }}</small>
                  </div>
                </article>
              </div>
              <p v-else class="empty-state-ok">
                <span class="signal-dot"></span>
                Açık uyarı yok. Tüm hava araçları ve servisler normal çalışıyor.
              </p>
            </section>
          </div>

          <!-- Fleet Table -->
          <section id="fleet" class="panel fleet-panel" aria-labelledby="fleet-title">
            <div class="panel-heading">
              <div>
                <span class="panel-kicker">HAVA ARAÇLARI</span>
                <h2 id="fleet-title">Filo durumu</h2>
              </div>
              <div class="heading-end">
                <span class="count-pill">{{ drones.length }} İHA</span>
                <button type="button" class="link-button" @click="setPage('fleet')">Telemetri →</button>
              </div>
            </div>
            <div v-if="drones.length" class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Hava aracı</th>
                    <th>Model</th>
                    <th>Durum</th>
                    <th>Batarya</th>
                    <th>Son irtifa</th>
                    <th>Son sinyal</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="drone in drones" :key="drone.id" class="clickable-tr" @click="openDrone(drone.id)">
                    <td>
                      <span class="drone-icon">◇</span>
                      <span class="drone-name">
                        {{ drone.name }}
                        <small>{{ drone.serial_number }}</small>
                      </span>
                    </td>
                    <td>{{ drone.model }}</td>
                    <td>
                      <span class="status" :class="fleetStatus(drone)">
                        {{ statusText[fleetStatus(drone)] || fleetStatus(drone) }}
                      </span>
                    </td>
                    <td>
                      <div class="battery">
                        <span>{{ drone.battery_percent }}%</span>
                        <span class="battery-track">
                          <i
                            :style="{ width: `${drone.battery_percent}%` }"
                            :class="batteryClass(drone.battery_percent)"
                          ></i>
                        </span>
                      </div>
                    </td>
                    <td class="mono">{{ drone.altitude_m == null ? '—' : `${Number(drone.altitude_m).toFixed(1)} m` }}</td>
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

        <footer>
          <span>ATLAS · UAV Mission Coordination</span>
          <span>PostgreSQL · Open-Meteo · SOA / Apache Camel ESB</span>
        </footer>
      </template>
    </main>
  </div>
</template>
