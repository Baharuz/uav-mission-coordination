<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import axios from 'axios'
import { fleetStatus, formatAltitude, formatCoord, formatTime, statusText } from '../utils/format'

const props = defineProps({
  api: { type: String, required: true },
  apiKey: { type: String, required: true },
  drones: { type: Array, default: () => [] },
  selectedDroneId: { type: [Number, String, null], default: null }
})

const emit = defineEmits(['select-drone', 'open-mission'])

const statusFilter = ref('all')
const searchQuery = ref('')
const historyLimit = ref(50)
const telemetryLoading = ref(false)
const telemetryError = ref('')
const telemetryRows = ref([])
const droneAssignments = ref([])

const filteredDrones = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()
  return props.drones.filter((drone) => {
    const state = fleetStatus(drone)
    if (statusFilter.value !== 'all' && state !== statusFilter.value) return false
    if (!query) return true
    return [drone.name, drone.serial_number, drone.model]
      .filter(Boolean)
      .some((field) => String(field).toLowerCase().includes(query))
  })
})

const selectedDrone = computed(() =>
  props.drones.find((d) => Number(d.id) === Number(props.selectedDroneId)) || null
)

const clock = ref(Date.now())
let clockTimer
onMounted(() => { clockTimer = setInterval(() => { clock.value = Date.now() }, 1000) })
onUnmounted(() => clearInterval(clockTimer))

function nedIsLive(drone) {
  return drone.position_valid === true &&
    clock.value - Date.parse(drone.measurement_timestamp) < 6000
}

function formatNed(north, east, down) {
  const meters = [north, east, down]
  return meters.every(Number.isFinite) ? meters.map((value) => value.toFixed(2)).join(' / ') : '—'
}

function connectionLabel(drone) {
  if (!drone) return '—'
  if (drone.connected === true) return drone.in_air ? 'PX4 Bağlı · Havada' : 'PX4 Bağlı · Yerde'
  if (drone.connected === false) return 'PX4 Bağlantısı Kesildi'
  return drone.last_seen ? 'Veritabanı Telemetrisi' : 'Sinyal Yok'
}

function connectionClass(drone) {
  if (!drone) return 'neutral'
  if (drone.connected === true) return 'online'
  if (drone.connected === false) return 'offline'
  return drone.last_seen ? 'degraded' : 'neutral'
}

// Chronological points for sparkline chart
const chartPoints = computed(() => [...telemetryRows.value].reverse())

function buildPolyline(items, getter, minVal, maxVal) {
  if (items.length < 2) return ''
  const width = 320
  const height = 76
  const pad = 6
  const values = items.map(getter).map(Number)
  const low = minVal != null ? minVal : Math.min(...values)
  const high = maxVal != null ? maxVal : Math.max(...values)
  const span = high - low || 1

  return values
    .map((val, idx) => {
      const x = pad + (idx / (values.length - 1)) * (width - pad * 2)
      const y = height - pad - ((val - low) / span) * (height - pad * 2)
      return `${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join(' ')
}

const altitudePath = computed(() => buildPolyline(chartPoints.value, (row) => row.altitude_m ?? 0, 0, null))
const batteryPath = computed(() => buildPolyline(chartPoints.value, (row) => row.battery_percent ?? 0, 0, 100))

async function fetchTelemetryHistory(droneId) {
  if (!droneId) {
    telemetryRows.value = []
    droneAssignments.value = []
    return
  }
  telemetryLoading.value = true
  telemetryError.value = ''
  try {
    const response = await axios.get(
      `${props.api}/api/fleet/${droneId}/telemetry`,
      {
        params: { limit: historyLimit.value },
        headers: { 'x-api-key': props.apiKey.trim() },
        timeout: 5000
      }
    )
    telemetryRows.value = response.data.telemetry || []
    droneAssignments.value = response.data.assignments || []
  } catch (err) {
    telemetryError.value = err.response?.data?.error || 'Telemetri geçmişi alınamadı.'
  } finally {
    telemetryLoading.value = false
  }
}

watch(
  () => props.selectedDroneId,
  (id) => {
    if (id) fetchTelemetryHistory(id)
  },
  { immediate: true }
)

watch(historyLimit, () => {
  if (props.selectedDroneId) fetchTelemetryHistory(props.selectedDroneId)
})

watch(
  () => props.drones,
  (list) => {
    if (!props.selectedDroneId && list.length) {
      emit('select-drone', list[0].id)
    }
  },
  { immediate: true }
)

onMounted(() => {
  if (props.selectedDroneId) {
    fetchTelemetryHistory(props.selectedDroneId)
  } else if (props.drones.length) {
    emit('select-drone', props.drones[0].id)
  }
})
</script>

<template>
  <div class="view-stack">
    <section class="toolbar-row">
      <div class="filter-tabs" role="tablist" aria-label="Filo durum filtresi">
        <button
          v-for="tab in [
            { id: 'all', label: 'Tümü' },
            { id: 'active', label: 'Aktif' },
            { id: 'idle', label: 'Hazır' },
            { id: 'maintenance', label: 'Bakımda' },
            { id: 'disconnected', label: 'Bağlantı kesildi' }
          ]"
          :key="tab.id"
          type="button"
          class="pill-button"
          :class="{ active: statusFilter === tab.id }"
          @click="statusFilter = tab.id"
        >
          {{ tab.label }}
        </button>
      </div>
      <div class="toolbar-actions">
        <input
          v-model="searchQuery"
          type="search"
          class="search-input"
          placeholder="İHA adı, seri no veya model ara…"
          aria-label="Filo arama"
        >
      </div>
    </section>

    <section v-if="drones.length" class="panel"
             aria-labelledby="ned-heading">
      <div class="panel-heading">
        <h2 id="ned-heading">Yerel konum</h2>
      </div>
      <div class="table-wrap">
        <table class="compact-table">
          <thead>
            <tr>
              <th>İHA / MAVLink ID</th>
              <th>Araç N / E / D (m)</th>
              <th>Görev N / E / D (m)</th>
              <th>Ölçüm zamanı</th>
              <th>Yatay belirsizlik</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="drone in drones" :key="drone.id">
              <td>
                <strong>{{ drone.serial_number }}</strong> · {{ drone.mav_system_id ?? '—' }}
              </td>
              <td>
                <template v-if="drone.measurement_timestamp">
                  <strong>{{ formatNed(drone.north_m, drone.east_m, drone.down_m) }}</strong>
                  <div>{{ drone.frame_id }}</div>
                </template>
                <template v-else>—</template>
              </td>
              <td>
                <template v-if="nedIsLive(drone) && drone.mission_frame_id">
                  <strong>{{ formatNed(drone.mission_north_m, drone.mission_east_m, drone.mission_down_m) }}</strong>
                  <div>{{ drone.mission_frame_id }}</div>
                </template>
                <template v-else>—</template>
              </td>
              <td>
                <span v-if="drone.measurement_timestamp" class="conn-pill"
                      :class="nedIsLive(drone) ? 'online' : 'offline'">
                  {{ nedIsLive(drone) ? 'Canlı' : 'Güncel değil' }}
                </span>
                <span v-else>Ölçüm eksik</span>
                <div v-if="drone.measurement_timestamp">{{ formatTime(drone.measurement_timestamp, true) }}</div>
              </td>
              <td>
                <template v-if="Number.isFinite(drone.horizontal_uncertainty_m)">
                  {{ drone.horizontal_uncertainty_m.toFixed(2) }} m
                  <div>{{ formatTime(drone.uncertainty_received_at, true) }}</div>
                </template>
                <template v-else>Eksik</template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="split-grid fleet-split">
      <section class="panel" aria-labelledby="fleet-list-heading">
        <div class="panel-heading">
          <div>
            <span class="panel-kicker">HAVA ARAÇLARI</span>
            <h2 id="fleet-list-heading">Filo envanteri</h2>
          </div>
          <span class="count-pill">{{ filteredDrones.length }} / {{ drones.length }} İHA</span>
        </div>

        <div v-if="filteredDrones.length" class="table-wrap">
          <table class="compact-table">
            <thead>
              <tr>
                <th>HAVA ARACI</th>
                <th>DURUM</th>
                <th>BAĞLANTI</th>
                <th>BATARYA</th>
                <th>SON İRTİFA</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="drone in filteredDrones"
                :key="drone.id"
                class="clickable-tr"
                :class="{ selected: Number(drone.id) === Number(selectedDroneId) }"
                @click="emit('select-drone', drone.id)"
              >
                <td>
                  <span class="drone-icon">◇</span>
                  <span class="drone-name">
                    {{ drone.name }}
                    <small>{{ drone.serial_number }} · {{ drone.model }}</small>
                  </span>
                </td>
                <td>
                  <span class="status" :class="fleetStatus(drone)">
                    {{ statusText[fleetStatus(drone)] || fleetStatus(drone) }}
                  </span>
                </td>
                <td>
                  <span class="conn-pill" :class="connectionClass(drone)">
                    <i></i>{{ connectionLabel(drone) }}
                  </span>
                </td>
                <td>
                  <div class="battery">
                    <span>{{ drone.battery_percent }}%</span>
                    <span class="battery-track">
                      <i :style="{ width: `${drone.battery_percent}%` }" :class="{ low: drone.battery_percent < 20 }"></i>
                    </span>
                  </div>
                </td>
                <td>{{ formatAltitude(drone.altitude_m) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="empty-state">Filtre kriterlerine uyan İHA bulunamadı.</p>
      </section>

      <div class="detail-stack">
        <section class="panel" aria-labelledby="drone-detail-heading">
          <div class="panel-heading">
            <div>
              <span class="panel-kicker">SEÇİLİ HAVA ARACI</span>
              <h2 id="drone-detail-heading">
                {{ selectedDrone ? `${selectedDrone.name} (${selectedDrone.serial_number})` : 'İHA seçin' }}
              </h2>
            </div>
            <div v-if="selectedDrone" class="badge-group">
              <span class="status" :class="fleetStatus(selectedDrone)">
                {{ statusText[fleetStatus(selectedDrone)] || fleetStatus(selectedDrone) }}
              </span>
              <span class="count-pill" :class="selectedDrone.available ? 'pill-ok' : 'pill-warn'">
                {{ selectedDrone.available ? 'Göreve uygun' : 'Uygun değil' }}
              </span>
            </div>
          </div>

          <div v-if="selectedDrone" class="panel-body detail-sections">
            <div class="kv-grid">
              <div class="kv-item">
                <span>Model</span>
                <strong>{{ selectedDrone.model }}</strong>
              </div>
              <div class="kv-item">
                <span>Bağlantı durumu</span>
                <strong>
                  <span class="conn-pill" :class="connectionClass(selectedDrone)">
                    <i></i>{{ connectionLabel(selectedDrone) }}
                  </span>
                </strong>
              </div>
              <div class="kv-item">
                <span>Batarya</span>
                <div class="battery">
                  <strong>{{ selectedDrone.battery_percent }}%</strong>
                  <span class="battery-track">
                    <i :style="{ width: `${selectedDrone.battery_percent}%` }" :class="{ low: selectedDrone.battery_percent < 20 }"></i>
                  </span>
                </div>
              </div>
              <div class="kv-item">
                <span>Son irtifa</span>
                <strong>{{ formatAltitude(selectedDrone.altitude_m) }}</strong>
              </div>
              <div v-if="nedIsLive(selectedDrone)" class="kv-item">
                <span>Yerel konum (N / E / D)</span>
                <strong>{{ formatNed(selectedDrone.north_m, selectedDrone.east_m, selectedDrone.down_m) }} m</strong>
              </div>
              <div v-else class="kv-item">
                <span>Son konum (Enlem, Boylam)</span>
                <strong>{{ formatCoord(selectedDrone.latitude, selectedDrone.longitude) }}</strong>
              </div>
              <div class="kv-item">
                <span>Son sinyal</span>
                <strong>{{ formatTime(selectedDrone.last_seen, true) }}</strong>
              </div>
            </div>

            <div v-if="selectedDrone.active_mission_id" class="info-banner compact-banner">
              <div>
                <strong>Aktif görev:</strong> #{{ selectedDrone.active_mission_id }} · {{ selectedDrone.active_mission_name }}
              </div>
              <button
                type="button"
                class="ghost-button compact"
                @click="emit('open-mission', selectedDrone.active_mission_id)"
              >
                Görevi aç →
              </button>
            </div>

            <div v-if="chartPoints.length >= 2" class="sparkline-grid">
              <div class="sub-card">
                <div class="subhead-row">
                  <span>İRTİFA TRENDİ (m)</span>
                  <small>{{ chartPoints.length }} örnek</small>
                </div>
                <svg class="sparkline" viewBox="0 0 320 76" preserveAspectRatio="none" aria-label="İrtifa grafiği">
                  <polyline :points="altitudePath" fill="none" stroke="#5de2cb" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
              </div>
              <div class="sub-card">
                <div class="subhead-row">
                  <span>BATARYA TRENDİ (%)</span>
                  <small>0–100%</small>
                </div>
                <svg class="sparkline" viewBox="0 0 320 76" preserveAspectRatio="none" aria-label="Batarya grafiği">
                  <polyline :points="batteryPath" fill="none" stroke="#f0b77b" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
              </div>
            </div>

            <div v-if="droneAssignments.length" class="sub-card">
              <div class="subhead-row">
                <h3>Görev atamaları</h3>
                <span class="count-pill">{{ droneAssignments.length }} kayıt</span>
              </div>
              <div class="mini-list">
                <div v-for="item in droneAssignments" :key="`${item.mission_id}-${item.assigned_at}`" class="mini-row">
                  <div>
                    <strong>#{{ item.mission_id }} · {{ item.mission_name }}</strong>
                    <small>Operatör: {{ item.operator_name }} · {{ formatTime(item.assigned_at) }}</small>
                  </div>
                  <button type="button" class="ghost-button compact" @click="emit('open-mission', item.mission_id)">
                    <span class="status" :class="item.mission_status">{{ statusText[item.mission_status] || item.mission_status }}</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
          <p v-else class="empty-state">Detay ve telemetri geçmişi için soldan bir İHA seçin.</p>
        </section>

        <section class="panel" aria-labelledby="telemetry-history-heading">
          <div class="panel-heading">
            <div>
              <span class="panel-kicker">TELEMETRİ GEÇMİŞİ · telemetry_drone_time_idx</span>
              <h2 id="telemetry-history-heading">Son telemetri kayıtları</h2>
            </div>
            <div class="toolbar-actions">
              <select v-model.number="historyLimit" class="compact-select" aria-label="Kayıt sayısı">
                <option :value="20">Son 20</option>
                <option :value="50">Son 50</option>
                <option :value="100">Son 100</option>
              </select>
              <button
                type="button"
                class="ghost-button compact"
                :disabled="telemetryLoading || !selectedDroneId"
                @click="fetchTelemetryHistory(selectedDroneId)"
              >
                {{ telemetryLoading ? '…' : '↻' }}
              </button>
            </div>
          </div>

          <p v-if="telemetryError" class="feedback-banner error">{{ telemetryError }}</p>
          <div v-else-if="telemetryRows.length" class="table-wrap max-scroll">
            <table class="compact-table">
              <thead>
                <tr>
                  <th>ZAMAN</th>
                  <th>İRTİFA</th>
                  <th>BATARYA</th>
                  <th>KONUM</th>
                  <th>GÖREV</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in telemetryRows" :key="row.id">
                  <td>{{ formatTime(row.recorded_at, true) }}</td>
                  <td>{{ formatAltitude(row.altitude_m) }}</td>
                  <td>{{ row.battery_percent }}%</td>
                  <td>{{ formatCoord(row.latitude, row.longitude) }}</td>
                  <td>{{ row.mission_name ? `#${row.mission_id} ${row.mission_name}` : '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="empty-state">
            {{ telemetryLoading ? 'Telemetri kayıtları yükleniyor…' : 'Bu İHA için kayıtlı telemetri verisi bulunamadı.' }}
          </p>
        </section>
      </div>
    </div>
  </div>
</template>
