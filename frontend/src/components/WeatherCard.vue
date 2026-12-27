<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import axios from 'axios'

const props = defineProps({
  api: { type: String, required: true },
  apiKey: { type: String, required: true },
  locationMismatch: { type: Object, default: null },
  externalTarget: { type: Object, default: null }
})

const emit = defineEmits(['weather-loaded', 'use-drone-location'])

const presets = [
  { id: 'manisa', label: 'Manisa (Merkez)', lat: 38.612, lon: 27.426 },
  { id: 'izmir', label: 'İzmir · Kıyı', lat: 38.4237, lon: 27.1428 },
  { id: 'istanbul', label: 'İstanbul · Marmara', lat: 41.0082, lon: 28.9784 },
  { id: 'canakkale', label: 'Çanakkale · Boğaz', lat: 40.1553, lon: 26.4142 },
  { id: 'custom', label: 'Özel koordinat', lat: null, lon: null }
]

const selectedPreset = ref('manisa')
const customLat = ref('38.612')
const customLon = ref('27.426')
const customLabel = ref('')
const weather = ref(null)
const errorText = ref('')
const loading = ref(true)

const decisions = {
  go: 'Uygun (GO)',
  caution: 'Dikkat',
  no_go: 'Uçuş engeli',
  unknown: 'Karar yok'
}

const profiles = [
  { key: 'quadcopter', label: 'Quadcopter', limit: 35 },
  { key: 'fixedWing', label: 'Sabit kanat', limit: 50 }
]

const number = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 1 })
const time = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul',
  dateStyle: 'short',
  timeStyle: 'short'
})

let refreshTimer
let request

const activeLabel = computed(() => {
  const preset = presets.find(item => item.id === selectedPreset.value)
  if (preset && preset.id !== 'custom') return preset.label
  if (customLabel.value) return customLabel.value
  const coords = weather.value?.coordinates
  return coords ? `${Number(coords.latitude).toFixed(3)}, ${Number(coords.longitude).toFixed(3)}` : 'Özel koordinat'
})

function currentParams() {
  if (selectedPreset.value === 'manisa') return {}
  if (selectedPreset.value === 'custom') {
    return { lat: customLat.value, lon: customLon.value }
  }
  const preset = presets.find(item => item.id === selectedPreset.value)
  return preset ? { lat: preset.lat, lon: preset.lon } : {}
}

function onPresetChange() {
  customLabel.value = ''
  const preset = presets.find(item => item.id === selectedPreset.value)
  if (preset && preset.lat != null) {
    customLat.value = String(preset.lat)
    customLon.value = String(preset.lon)
    refresh()
  }
}

function decisionKey(profileResult) {
  const key = profileResult?.decision
  return key && decisions[key] ? key : 'unknown'
}

function windBarWidth(speedKmh) {
  const pct = Math.min(100, Math.max(4, (Number(speedKmh || 0) / 55) * 100))
  return `${pct.toFixed(0)}%`
}

function windTone(speedKmh) {
  const v = Number(speedKmh || 0)
  if (v > 35) return 'high'
  if (v > 25) return 'mid'
  return 'low'
}

async function refresh() {
  request?.abort()
  const controller = new AbortController()
  request = controller
  loading.value = true
  errorText.value = ''
  try {
    const params = currentParams()
    const { data } = await axios.get(`${props.api}/api/weather`, {
      headers: { 'x-api-key': props.apiKey.trim() },
      params,
      signal: controller.signal,
      timeout: 6000
    })
    if (!controller.signal.aborted) {
      weather.value = data
      emit('weather-loaded', {
        coordinates: data.coordinates || null,
        label: activeLabel.value,
        weather: data
      })
    }
  } catch (err) {
    if (!controller.signal.aborted) {
      weather.value = null
      errorText.value = err.response?.data?.error || 'Hava durumu verisine şu anda ulaşılamıyor.'
      emit('weather-loaded', { coordinates: null, label: activeLabel.value, weather: null })
    }
  } finally {
    if (!controller.signal.aborted) {
      request = undefined
      loading.value = false
    }
  }
}

watch(
  () => props.externalTarget?.nonce,
  (nonce) => {
    if (!nonce || !props.externalTarget) return
    selectedPreset.value = 'custom'
    customLat.value = Number(props.externalTarget.lat).toFixed(4)
    customLon.value = Number(props.externalTarget.lon).toFixed(4)
    customLabel.value = props.externalTarget.label || ''
    refresh()
  }
)

onMounted(() => {
  refresh()
  refreshTimer = setInterval(refresh, 5 * 60 * 1000)
})

onUnmounted(() => {
  clearInterval(refreshTimer)
  request?.abort()
})
</script>

<template>
  <section class="panel weather-card" aria-labelledby="weather-title">
    <header class="weather-header">
      <div class="weather-title-group">
        <div class="weather-title-row">
          <span class="weather-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z" />
            </svg>
          </span>
          <div>
            <h2 id="weather-title">
              Uçuş uygunluğu
              <span class="weather-loc">· {{ activeLabel }}</span>
            </h2>
            <p v-if="weather" class="weather-subtitle">
              {{ weather.condition }} · Gözlem {{ time.format(new Date(weather.observedAt)) }} (TSİ)
            </p>
          </div>
        </div>
      </div>

      <div class="weather-controls">
        <button
          v-if="locationMismatch"
          type="button"
          class="mismatch-chip"
          :title="`${locationMismatch.droneName} konumuna (${locationMismatch.lat.toFixed(3)}, ${locationMismatch.lon.toFixed(3)}) geç`"
          @click="emit('use-drone-location')"
        >
          <span class="mismatch-dot"></span>
          İHA konumuyla eşleşmiyor · Eşitle
        </button>

        <select v-model="selectedPreset" class="weather-select" aria-label="Uçuş bölgesi seçin" @change="onPresetChange">
          <option v-for="preset in presets" :key="preset.id" :value="preset.id">{{ preset.label }}</option>
        </select>

        <form v-if="selectedPreset === 'custom'" class="coord-form" @submit.prevent="customLabel = ''; refresh()">
          <input v-model="customLat" type="number" step="0.0001" min="-90" max="90" aria-label="Enlem" placeholder="Enlem" required>
          <input v-model="customLon" type="number" step="0.0001" min="-180" max="180" aria-label="Boylam" placeholder="Boylam" required>
          <button type="submit" class="weather-btn" :disabled="loading">Sorgula</button>
        </form>

        <button v-else type="button" class="weather-btn" :disabled="loading" title="Hava durumunu yenile" @click="refresh">
          {{ loading ? '…' : '↻' }}
        </button>

        <a class="weather-source" href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo ↗</a>
      </div>
    </header>

    <div v-if="weather" class="weather-body">
      <div class="atmo-strip">
        <div class="atmo-item temp-highlight">
          <span class="atmo-label">Sıcaklık</span>
          <strong class="atmo-val">{{ number.format(weather.temperatureC) }} °C</strong>
        </div>
        <div class="atmo-item">
          <span class="atmo-label">Rüzgâr (10 m)</span>
          <strong class="atmo-val">{{ number.format(weather.windSpeedKmh) }} km/sa <small>{{ weather.windDirection }}</small></strong>
        </div>
        <div class="atmo-item">
          <span class="atmo-label">Yağış</span>
          <strong class="atmo-val">{{ number.format(weather.precipitationMm) }} mm</strong>
        </div>
        <div class="atmo-item">
          <span class="atmo-label">Nem</span>
          <strong class="atmo-val">%{{ number.format(weather.humidityPercent) }}</strong>
        </div>
      </div>

      <div v-if="weather.flightOutlook?.length" class="outlook-wrap">
        <div class="outlook-bar">
          <span class="outlook-title">İrtifa rüzgâr profili</span>
          <span class="threshold-pill">Rüzgâr sınırı · Quadcopter 35 km/sa · Sabit kanat 50 km/sa</span>
        </div>
        <table class="outlook-table">
          <thead>
            <tr>
              <th scope="col">İrtifa</th>
              <th scope="col">Rüzgâr hızı</th>
              <th scope="col">Quadcopter</th>
              <th scope="col">Sabit kanat</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="level in weather.flightOutlook" :key="level.windHeightM">
              <td class="alt-cell">
                <span class="alt-pill">{{ level.windHeightM }} m</span>
              </td>
              <td class="wind-cell">
                <div class="wind-meter">
                  <span class="wind-reading">{{ number.format(level.windSpeedKmh) }} km/sa</span>
                  <span class="wind-track" aria-hidden="true">
                    <i :class="windTone(level.windSpeedKmh)" :style="{ width: windBarWidth(level.windSpeedKmh) }"></i>
                  </span>
                </div>
              </td>
              <td v-for="profile in profiles" :key="profile.key">
                <span
                  class="flight-badge"
                  :class="decisionKey(level[profile.key])"
                  :title="level[profile.key]?.reasons?.join(' ') || 'Değerlendirme verisi yok'"
                >
                  <i class="badge-dot" aria-hidden="true"></i>
                  {{ decisions[decisionKey(level[profile.key])] }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
        <p class="outlook-footnote">
          Görevler sekmesinde ilk rota noktası ve atanmış İHA pil düzeyiyle otomatik kalkış öncesi (preflight) kontrolü yapılır.
        </p>
      </div>
    </div>

    <p v-else role="status" class="weather-state">
      {{ loading ? 'Hava durumu ve irtifa rüzgâr profili yükleniyor…' : (errorText || 'Hava durumu verisine şu anda ulaşılamıyor.') }}
    </p>
  </section>
</template>

<style scoped>
.weather-card {
  overflow: hidden;
}

.weather-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border-subtle);
  background: rgba(19, 32, 54, 0.35);
}

.weather-title-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.weather-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: rgba(56, 189, 248, 0.14);
  border: 1px solid rgba(56, 189, 248, 0.28);
  color: #38bdf8;
  display: grid;
  place-items: center;
  flex: none;
}

.weather-icon svg {
  width: 19px;
  height: 19px;
}

.weather-header h2 {
  margin: 0;
  font-family: var(--font-display);
  font-size: 15.5px;
  font-weight: 700;
  color: #f4f9ff;
}

.weather-loc {
  color: #7dd3fc;
  font-weight: 600;
}

.weather-subtitle {
  margin: 2px 0 0;
  font-size: 11.5px;
  color: var(--text-muted);
}

.weather-controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.mismatch-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  border: 1px solid rgba(251, 191, 36, 0.38);
  background: rgba(245, 158, 11, 0.12);
  color: #fde68a;
  border-radius: 999px;
  padding: 5px 11px;
  font-size: 11.5px;
  font-weight: 600;
  transition: background 0.15s ease, border-color 0.15s ease;
}

.mismatch-chip:hover {
  background: rgba(245, 158, 11, 0.22);
  border-color: rgba(251, 191, 36, 0.68);
}

.mismatch-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #fbbf24;
  box-shadow: 0 0 8px rgba(251, 191, 36, 0.8);
}

.weather-select,
.coord-form input {
  background: var(--bg-input);
  color: var(--text-primary);
  border: 1px solid var(--border-default);
  border-radius: 8px;
  padding: 6px 10px;
  font-size: 12px;
}

.coord-form {
  display: flex;
  align-items: center;
  gap: 6px;
}

.coord-form input {
  width: 88px;
  font-variant-numeric: tabular-nums;
}

.weather-btn {
  background: rgba(45, 212, 191, 0.12);
  color: #5eead4;
  border: 1px solid rgba(45, 212, 191, 0.3);
  border-radius: 8px;
  padding: 6px 11px;
  font-size: 12px;
  font-weight: 600;
  transition: background 0.15s ease;
}

.weather-btn:hover:not(:disabled) {
  background: rgba(45, 212, 191, 0.22);
}

.weather-source {
  color: var(--text-muted);
  font-size: 11px;
  padding: 4px 6px;
  border-radius: 6px;
  transition: color 0.15s ease;
}

.weather-source:hover {
  color: var(--accent-teal);
}

.weather-body {
  padding: 16px 20px 18px;
  display: grid;
  gap: 16px;
}

.atmo-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.outlook-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.outlook-title {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--text-muted);
}

.threshold-pill {
  font-size: 11px;
  color: var(--text-secondary);
  background: rgba(148, 178, 210, 0.08);
  border: 1px solid var(--border-subtle);
  padding: 3px 10px;
  border-radius: 999px;
  font-variant-numeric: tabular-nums;
}

.atmo-item {
  background: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 11px 13px;
  display: grid;
  gap: 4px;
}

.atmo-item.temp-highlight {
  background: linear-gradient(135deg, rgba(45, 212, 191, 0.1), rgba(56, 189, 248, 0.06));
  border-color: rgba(45, 212, 191, 0.24);
}

.atmo-item.threshold-item {
  background: rgba(15, 25, 42, 0.85);
}

.atmo-label {
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--text-muted);
}

.atmo-val {
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 700;
  color: #f4f9ff;
  font-variant-numeric: tabular-nums;
}

.atmo-item.temp-highlight .atmo-val {
  color: #5eead4;
}

.atmo-val small {
  font-family: var(--font-sans);
  font-size: 11.5px;
  font-weight: 500;
  color: var(--text-muted);
}

.outlook-wrap {
  overflow-x: auto;
}

.outlook-table {
  width: 100%;
  min-width: 520px;
  border-collapse: collapse;
}

.outlook-table th {
  position: static;
  background: transparent;
  padding: 8px 12px;
  border-bottom: 1px solid var(--border-subtle);
  font-size: 10.5px;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

.outlook-table td {
  display: table-cell;
  padding: 11px 12px;
  border-top: 1px solid var(--border-subtle);
  font-size: 13px;
}

.outlook-table tbody tr:hover {
  background: rgba(255, 255, 255, 0.025);
}

.alt-pill {
  display: inline-block;
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 600;
  color: #dbeafe;
  background: rgba(56, 189, 248, 0.1);
  border: 1px solid rgba(56, 189, 248, 0.22);
  padding: 3px 9px;
  border-radius: 6px;
}

.wind-meter {
  display: flex;
  align-items: center;
  gap: 12px;
}

.wind-reading {
  min-width: 78px;
  font-weight: 600;
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}

.wind-track {
  flex: 1;
  max-width: 120px;
  height: 6px;
  border-radius: 999px;
  background: rgba(148, 178, 210, 0.12);
  overflow: hidden;
}

.wind-track i {
  display: block;
  height: 100%;
  border-radius: 999px;
}

.wind-track i.low {
  background: linear-gradient(90deg, #2dd4bf, #34d399);
}

.wind-track i.mid {
  background: linear-gradient(90deg, #f59e0b, #fbbf24);
}

.wind-track i.high {
  background: linear-gradient(90deg, #f43f5e, #fb7185);
}

.flight-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border-radius: 999px;
  padding: 4px 11px;
  font-size: 11.5px;
  font-weight: 700;
  white-space: nowrap;
}

.badge-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.flight-badge.go {
  color: #6ee7b7;
  background: rgba(16, 185, 129, 0.14);
  border: 1px solid rgba(52, 211, 153, 0.28);
}

.flight-badge.caution {
  color: #fcd34d;
  background: rgba(245, 158, 11, 0.14);
  border: 1px solid rgba(251, 191, 36, 0.3);
}

.flight-badge.no_go {
  color: #fda4af;
  background: rgba(244, 63, 94, 0.14);
  border: 1px solid rgba(251, 113, 133, 0.32);
}

.flight-badge.unknown {
  color: #fcd34d;
  background: rgba(245, 158, 11, 0.08);
  border: 1px dashed rgba(251, 191, 36, 0.3);
}

.outlook-footnote {
  margin: 12px 0 0;
  font-size: 11.5px;
  color: var(--text-muted);
}

.weather-state {
  margin: 0;
  padding: 20px;
  font-size: 13px;
  color: var(--text-muted);
}

@media (max-width: 720px) {
  .atmo-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .wind-track {
    display: none;
  }
}
</style>
