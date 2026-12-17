<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import axios from 'axios'

const props = defineProps({
  api: { type: String, required: true },
  apiKey: { type: String, required: true }
})
const weather = ref(null)
const loading = ref(true)
const number = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 1 })
const time = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul', dateStyle: 'short', timeStyle: 'short'
})
let refreshTimer
let request

async function refresh() {
  if (request) return
  const controller = new AbortController()
  request = controller
  try {
    const { data } = await axios.get(`${props.api}/api/weather`, {
      headers: { 'x-api-key': props.apiKey.trim() },
      signal: controller.signal,
      timeout: 6000
    })
    weather.value = data
  } catch {
    if (!controller.signal.aborted) weather.value = null
  } finally {
    request = undefined
    loading.value = false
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
      <h2 id="weather-title">Hava durumu <span>· {{ weather?.location ?? 'Manisa' }}</span></h2>
      <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo</a>
    </header>
    <div v-if="weather" class="weather-content">
      <div class="temperature">
        <strong>{{ number.format(weather.temperatureC) }} °C</strong>
        <span>{{ weather.condition }}</span>
      </div>
      <dl class="weather-details">
        <div><dt>Rüzgâr hızı</dt><dd>{{ number.format(weather.windSpeedKmh) }} km/sa</dd></div>
        <div><dt>Rüzgâr yönü</dt><dd>{{ weather.windDirection }}</dd></div>
        <div><dt>Yağış</dt><dd>{{ number.format(weather.precipitationMm) }} mm</dd></div>
        <div><dt>Nem</dt><dd>%{{ number.format(weather.humidityPercent) }}</dd></div>
      </dl>
      <small class="weather-time">{{ time.format(new Date(weather.observedAt)) }} (TSİ)</small>
    </div>
    <p v-else role="status" class="weather-state">
      {{ loading ? 'Hava durumu yükleniyor…' : 'Hava durumu verisine şu anda ulaşılamıyor.' }}
    </p>
  </section>
</template>

<style scoped>
.weather-card{margin-top:18px;padding:18px 22px}
.weather-heading{display:flex;align-items:baseline;justify-content:space-between;gap:12px}
.weather-heading h2{margin:0;font-size:17px}
.weather-heading h2 span,.weather-details dt,.weather-state,.weather-time{color:#95adbf}
.weather-heading a{color:#78cfc6;font-size:11px}
.weather-content{display:grid;grid-template-columns:minmax(120px,1fr) minmax(0,4fr);gap:12px 24px;margin-top:14px;align-items:center}
.temperature{display:grid;gap:3px}
.temperature strong{font-size:29px;line-height:1.1;color:#8de2d9}
.temperature span{font-size:13px}
.weather-details{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:0}
.weather-details dt,.weather-time,.weather-state{font-size:12px}
.weather-details dd{margin:4px 0 0;font-weight:650;font-size:14px}
.weather-time{grid-column:1 / -1}
.weather-state{margin:14px 0 0}
@media(max-width:720px){
  .weather-content{grid-template-columns:1fr}
  .weather-details{grid-template-columns:repeat(2,minmax(0,1fr))}
}
</style>
