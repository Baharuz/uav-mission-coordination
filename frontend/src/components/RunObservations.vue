<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import axios from 'axios'
import { formatTime } from '../utils/format'

const props = defineProps({
  api: { type: String, required: true },
  apiKey: { type: String, required: true },
  missionId: { type: [Number, String], required: true }
})
const report = ref(null)
const error = ref(false)
const failures = computed(() => report.value?.handoffs.filter(row => row.outcome === 'failed') ?? [])
const accepted = computed(() => report.value?.handoffs.filter(row => row.outcome === 'accepted') ?? [])
const labels = {
  position_missing: 'Konum eksik',
  position_invalid: 'Konum geçersiz',
  position_stale: 'Konum eski',
  uncertainty_missing: 'Belirsizlik eksik',
  battery_missing: 'Batarya eksik'
}
let request
let timer

async function load() {
  if (request) return
  const controller = new AbortController()
  request = controller
  try {
    const response = await axios.get(`${props.api}/api/missions/${props.missionId}/observations`, {
      headers: { 'x-api-key': props.apiKey.trim() },
      signal: controller.signal,
      timeout: 5000
    })
    if (!controller.signal.aborted) {
      report.value = response.data
      error.value = false
    }
  } catch {
    if (!controller.signal.aborted) error.value = true
  } finally {
    if (request === controller) request = undefined
  }
}

watch(() => props.missionId, () => {
  request?.abort()
  request = undefined
  report.value = null
  error.value = false
  load()
}, { immediate: true })
onMounted(() => { timer = setInterval(load, 5000) })
onUnmounted(() => {
  clearInterval(timer)
  request?.abort()
})

function ned(row) {
  const common = !!row.mission_frame_id
  const values = common
    ? [row.mission_north_m, row.mission_east_m, row.mission_down_m]
    : [row.north_m, row.east_m, row.down_m]
  return values.every(Number.isFinite)
    ? values.map(value => value.toFixed(2)).join(' / ')
    : '—'
}
</script>

<template>
  <section class="panel" aria-labelledby="run-observations-title">
    <div class="panel-heading">
      <h2 id="run-observations-title">Koşu #{{ missionId }} · Ölçümler ve görev devri</h2>
    </div>
    <p v-if="error" class="panel-body" role="status">Koşu verileri güncellenemedi.</p>
    <p v-else-if="!report" class="panel-body" role="status">Koşu verileri yükleniyor…</p>
    <div v-if="report" class="run-content">
      <div v-if="report.observations.length" class="table-wrap">
        <table class="compact-table">
          <thead><tr><th>İHA</th><th>Ölçüm zamanı</th><th>N / E / D (m)</th>
            <th>Yatay belirsizlik</th><th>Batarya</th><th>Ölçüm durumu</th></tr></thead>
          <tbody>
            <tr v-for="row in report.observations" :key="row.drone_id">
              <td>{{ row.serial_number }}</td>
              <td>{{ formatTime(row.measurement_timestamp, true) }}</td>
              <td>{{ ned(row) }}<small v-if="row.mission_frame_id || row.frame_id">{{ row.mission_frame_id || row.frame_id }}</small></td>
              <td>{{ row.horizontal_uncertainty_m == null ? 'Eksik' : row.horizontal_uncertainty_m.toFixed(2) + ' m' }}</td>
              <td>{{ row.battery_percent == null ? 'Eksik' : '%' + row.battery_percent }}</td>
              <td :class="{ warning: row.missing.length }">{{ row.missing.length ? row.missing.map(flag => labels[flag]).join(' · ') : 'Tam' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else>Koşuya atanmış araç bulunmuyor.</p>

      <section v-for="group in [
        { title: 'Kabul edilen devirler', rows: accepted },
        { title: 'Başarısız devirler', rows: failures, failed: true }
      ]" :key="group.title" class="handoffs" :class="{ 'failed-handoffs': group.failed }">
        <h3>{{ group.title }}</h3>
        <p v-if="!group.rows.length">Kayıt yok.</p>
        <article v-for="event in group.rows" :key="event.version" class="handoff">
          <strong>{{ event.previous_serial }} → {{ event.new_serial }} · Sürüm {{ event.version }}</strong>
          <span>{{ event.method }} · {{ event.decision_reason }}</span>
          <small>Kayıt {{ formatTime(event.recorded_at, true) }} · Kabul {{ formatTime(event.accepted_at, true) }} · Yetki bitişi {{ formatTime(event.lease_expires_at, true) }}</small>
          <span v-if="event.error_reason" class="warning">{{ event.error_reason }}</span>
          <details>
            <summary>Karar anındaki ölçümler</summary>
            <small v-for="row in event.observations" :key="row.drone_id">
              {{ row.serial_number }} · {{ formatTime(row.measurement_timestamp, true) }} ·
              {{ ned(row) }} m · {{ row.mission_frame_id || row.frame_id || 'Çerçeve eksik' }} ·
              {{ row.horizontal_uncertainty_m == null ? 'Belirsizlik eksik' : row.horizontal_uncertainty_m.toFixed(2) + ' m' }} ·
              {{ row.battery_percent == null ? 'Batarya eksik' : '%' + row.battery_percent }}
              {{ row.missing.length ? ' · ' + row.missing.map(flag => labels[flag]).join(' · ') : '' }}
            </small>
          </details>
        </article>
      </section>
    </div>
  </section>
</template>

<style scoped>
.run-content{display:grid;gap:14px;padding:16px}
.handoffs{border:1px solid #355567;border-radius:8px;padding:12px 15px}
.failed-handoffs{border-color:#a45c4d}
.handoff{display:grid;gap:5px;padding:10px 0;border-top:1px solid #355567}
h3,p{margin:0}
p,small{color:#a4bdcb}
small{display:block}
.warning{color:#ffb894}
</style>
