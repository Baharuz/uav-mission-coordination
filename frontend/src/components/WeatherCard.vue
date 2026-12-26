<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import axios from 'axios'

const props = defineProps({
  api: { type: String, required: true },
  apiKey: { type: String, required: true }
})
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
const weather = ref(null)
const errorText = ref('')
const decisions = { go: 'GO', caution: 'DİKKAT', no_go: 'NO-GO' }
const profiles = ['quadcopter', 'fixedWing']
const loading = ref(true)
const number = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 1 })
const time = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul', dateStyle: 'short', timeStyle: 'short'
})
let refreshTimer
let request

const activeLabel = computed(() => {
  const preset = presets.find(item => item.id === selectedPreset.value)
  if (preset && preset.id !== 'custom') return preset.label
  const coords = weather.value?.coordinates
  return coords ? `${coords.latitude}, ${coords.longitude}` : 'Özel koordinat'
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
  const preset = presets.find(item => item.id === selectedPreset.value)
  if (preset && preset.lat != null) {
    customLat.value = String(preset.lat)
    customLon.value = String(preset.lon)
    refresh()
  }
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
    if (!controller.signal.aborted) weather.value = data
  } catch (err) {
    if (!controller.signal.aborted) {
      weather.value = null
      errorText.value = err.response?.data?.error || 'Hava durumu verisine şu anda ulaşılamıyor.'
    }
  } finally {
    if (!controller.signal.aborted) {
      request = undefined
      loading.value = false
    }
  }
}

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
    <header class="weather-heading">
      <h2 id="weather-title">Hava durumu &amp; uçuş uygunluğu <span>· {{ activeLabel }}</span></h2>
      <div class="weather-controls">
        <select v-model="selectedPreset" aria-label="Uçuş bölgesi seçin" @change="onPresetChange">
          <option v-for="preset in presets" :key="preset.id" :value="preset.id">{{ preset.label }}</option>
        </select>
        <form v-if="selectedPreset === 'custom'" class="coord-form" @submit.prevent="refresh">
          <input v-model="customLat" type="number" step="0.0001" min="-90" max="90" aria-label="Enlem" placeholder="Enlem" required>
          <input v-model="customLon" type="number" step="0.0001" min="-180" max="180" aria-label="Boylam" placeholder="Boylam" required>
          <button type="submit" :disabled="loading">Sorgula</button>
        </form>
        <button v-else type="button" class="refresh-btn" :disabled="loading" @click="refresh">
          {{ loading ? '…' : '↻' }}
        </button>
        <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo</a>
      </div>
    </header>
    <div v-if="weather" class="weather-content">
      <div class="temperature">
        <strong>{{ number.format(weather.temperatureC) }} °C</strong>
        <span>{{ weather.condition }}</span>
      </div>
      <dl class="weather-details">
        <div><dt>Rüzgâr · 10 m</dt><dd>{{ number.format(weather.windSpeedKmh) }} km/sa</dd></div>
        <div><dt>Yön · 10 m</dt><dd>{{ weather.windDirection }}</dd></div>
        <div><dt>Yağış</dt><dd>{{ number.format(weather.precipitationMm) }} mm</dd></div>
        <div><dt>Nem</dt><dd>%{{ number.format(weather.humidityPercent) }}</dd></div>
      </dl>
      <div v-if="weather.flightOutlook?.length" class="flight-outlook">
        <table>
          <caption>İrtifaya göre genel uçuş uygunluğu</caption>
          <thead>
            <tr><th scope="col">Seviye</th><th scope="col">Rüzgâr</th><th scope="col">Quadcopter</th><th scope="col">Fixed Wing</th></tr>
          </thead>
          <tbody>
            <tr v-for="level in weather.flightOutlook" :key="level.windHeightM">
              <th scope="row">{{ level.windHeightM }} m</th>
              <td>{{ number.format(level.windSpeedKmh) }} km/sa</td>
              <td v-for="key in profiles" :key="key">
                <span class="flight-badge" :class="level[key].decision"
                  :title="level[key].reasons.join(' ')" :aria-label="decisions[level[key].decision] + ': ' + level[key].reasons.join(' ')">
                  {{ decisions[level[key].decision] }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
        <p>Görevler sekmesinde ilk rota noktası ve atanmış İHA pil düzeyiyle otomatik kalkış kontrolü yapılır.</p>
      </div>
      <small class="weather-time">{{ time.format(new Date(weather.observedAt)) }} (TSİ)</small>
    </div>
    <p v-else role="status" class="weather-state">
      {{ loading ? 'Hava durumu yükleniyor…' : (errorText || 'Hava durumu verisine şu anda ulaşılamıyor.') }}
    </p>
  </section>
</template>

<style scoped>
.weather-card{margin-top:18px;padding:18px 22px}
.weather-heading{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px}
.weather-heading h2{margin:0;font-size:17px}
.weather-heading h2 span,.weather-details dt,.weather-state,.weather-time{color:#95adbf}
.weather-controls{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.weather-controls select,.coord-form input{background:#0f1d2c;color:#e5f0f7;border:1px solid #294156;border-radius:6px;padding:5px 8px;font-size:12px}
.coord-form{display:flex;align-items:center;gap:6px}
.coord-form input{width:92px}
.coord-form button,.refresh-btn{background:#153147;color:#8de2d9;border:1px solid #2c5570;border-radius:6px;padding:5px 10px;font-size:12px;cursor:pointer}
.coord-form button:disabled,.refresh-btn:disabled{opacity:.6;cursor:default}
.weather-heading a{color:#78cfc6;font-size:11px}
.weather-content{display:grid;grid-template-columns:minmax(120px,1fr) minmax(0,4fr);gap:12px 24px;margin-top:14px;align-items:center}
.temperature{display:grid;gap:3px}
.temperature strong{font-size:29px;line-height:1.1;color:#8de2d9}
.temperature span{font-size:13px}
.weather-details{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:0}
.weather-details dt,.weather-time,.weather-state{font-size:12px}
.weather-details dd{margin:4px 0 0;font-weight:650;font-size:14px}
.flight-outlook,.weather-time{grid-column:1 / -1}
.flight-outlook{border-top:1px solid #294156;padding-top:12px;overflow-x:auto}
.flight-outlook table{width:100%;min-width:310px;border-collapse:collapse;font-size:13px}
.flight-outlook caption{text-align:left;font-weight:650;margin-bottom:8px}
.flight-outlook th,.flight-outlook td{text-align:left;padding:6px 4px;white-space:nowrap}
.flight-outlook thead th,.flight-outlook p{color:#95adbf;font-size:12px}
.flight-outlook p{margin:8px 0 0}
.flight-badge{display:inline-block;border-radius:5px;padding:3px 8px;font-size:11px;font-weight:700}
.flight-badge.go{color:#8de2d9;background:#123d3c}
.flight-badge.caution{color:#ffda8a;background:#493718}
.flight-badge.no_go{color:#ffabab;background:#4d2632}
.weather-state{margin:14px 0 0}
@media(max-width:720px){
  .weather-content{grid-template-columns:1fr}
  .weather-details{grid-template-columns:repeat(2,minmax(0,1fr))}
}
</style>
