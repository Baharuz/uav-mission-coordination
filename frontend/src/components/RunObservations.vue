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
const showHistory = ref(false)
const rows = computed(() => showHistory.value
  ? report.value?.records ?? []
  : report.value?.observations ?? [])
const coordinate = (row, axis) => {
  const value = row[row.mission_frame_id ? `mission_${axis}_m` : `${axis}_m`]
  return Number.isFinite(value) ? value.toFixed(2) : 'Eksik'
}
const failures = computed(() => report.value?.handoffs.filter(row => row.outcome === 'failed') ?? [])
const approved = computed(() => report.value?.handoffs.filter(row => row.approval_status === 'approved') ?? [])
const unapproved = computed(() => report.value?.handoffs.filter(row => row.approval_status === 'unapproved') ?? [])

function leaseDuration(event) {
  if (!event.accepted_at || !event.lease_expires_at) return '—'
  const seconds = (Date.parse(event.lease_expires_at) - Date.parse(event.accepted_at)) / 1000
  return Number.isFinite(seconds) ? `${new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 3 }).format(seconds)} sn` : '—'
}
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
  showHistory.value = false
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
      <div class="run-table-heading">
        <h3>Koşu kayıtları</h3>
        <div class="run-table-actions" aria-label="Ölçüm görünümü">
          <button type="button" :aria-pressed="!showHistory" @click="showHistory = false">Son ölçümler</button>
          <button type="button" :aria-pressed="showHistory" @click="showHistory = true">Ölçüm geçmişi</button>
        </div>
      </div>
      <p v-if="showHistory">Son 100 kayıt</p>
      <div v-if="rows.length" class="table-wrap">
        <table class="compact-table run-table" aria-label="Koşu kayıtları">
          <thead><tr><th>Koşu kimliği</th><th>Araç</th><th>Ölçüm zamanı</th>
            <th>Kuzey (m)</th><th>Doğu (m)</th><th>Aşağı (m)</th>
            <th>Belirsizlik (m)</th><th>Pil (%)</th><th>Ölçüm durumu</th></tr></thead>
          <tbody>
            <tr v-for="row in rows" :key="row.id ?? row.drone_id">
              <td>{{ row.run_id ?? report.run_id }}</td>
              <td>{{ row.serial_number }}<small v-if="row.mission_frame_id || row.frame_id"
                :title="row.mission_frame_id || row.frame_id">{{ row.mission_frame_id || row.frame_id }}</small></td>
              <td>{{ row.measurement_timestamp ? formatTime(row.measurement_timestamp, true) : 'Eksik' }}</td>
              <td>{{ coordinate(row, 'north') }}</td>
              <td>{{ coordinate(row, 'east') }}</td>
              <td>{{ coordinate(row, 'down') }}</td>
              <td>{{ row.horizontal_uncertainty_m == null ? 'Eksik' : row.horizontal_uncertainty_m.toFixed(2) + ' m' }}</td>
              <td>{{ row.battery_percent == null ? 'Eksik' : '%' + row.battery_percent }}</td>
              <td :class="{ warning: row.missing.length }">{{ row.missing.length ? row.missing.map(flag => labels[flag]).join(' · ') : 'Tam' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else>{{ showHistory ? 'Bu koşuda kayıtlı ölçüm bulunmuyor.' : 'Koşuya atanmış araç bulunmuyor.' }}</p>

      <section v-for="group in [
        { title: 'Onaylanan devirler', rows: approved, kind: 'approved' },
        { title: 'Onaysız devirler', rows: unapproved, kind: 'unapproved' },
        { title: 'Başarısız devirler', rows: failures, kind: 'failed' }
      ]" :key="group.title" class="handoffs" :class="group.kind + '-handoffs'" :aria-labelledby="'handoffs-' + group.kind">
        <h3 :id="'handoffs-' + group.kind">{{ group.title }}</h3>
        <p v-if="!group.rows.length">Kayıt yok.</p>
        <article v-for="event in group.rows" :key="event.version" class="handoff">
          <strong>{{ event.previous_serial }} → {{ event.new_serial }} · Sürüm {{ event.version }}</strong>
          <span>{{ event.method }} · {{ event.decision_reason }}</span>
          <dl class="handoff-fields">
            <div><dt>Kayıt</dt><dd>{{ formatTime(event.recorded_at, true) }}</dd></div>
            <div><dt>Kabul</dt><dd>{{ formatTime(event.accepted_at, true) }}</dd></div>
            <div><dt>Onay</dt><dd>{{ event.approved_at ? formatTime(event.approved_at, true) : 'Onay yok' }}</dd></div>
            <div><dt>Yetki süresi</dt><dd>{{ leaseDuration(event) }}</dd></div>
            <div><dt>Yetki bitişi</dt><dd>{{ formatTime(event.lease_expires_at, true) }}</dd></div>
            <div><dt>Hata nedeni</dt><dd :class="{ warning: event.error_reason }">{{ event.error_reason || '—' }}</dd></div>
          </dl>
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
.run-table-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.run-table-actions{display:flex;gap:6px;flex-wrap:wrap}
.run-table-actions button{background:#172b44;color:#a4bdcb;border:1px solid #355567;border-radius:6px;padding:7px 10px;cursor:pointer}
.run-table-actions button[aria-pressed="true"]{color:#8de2d9;border-color:#5bc8bc}
.run-table{min-width:900px}
.run-table td{white-space:nowrap}
.run-table td small{max-width:170px;overflow:hidden;text-overflow:ellipsis}
.handoffs{border:1px solid #355567;border-radius:8px;padding:12px 15px}
.approved-handoffs{border-color:#3f827b}
.unapproved-handoffs{border-color:#b78a49}
.failed-handoffs{border-color:#a45c4d}
.handoff-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px;margin:4px 0}
.handoff-fields dt{font-size:11px;color:#a4bdcb}
.handoff-fields dd{margin:4px 0 0;font-size:13px}
.handoff{display:grid;gap:5px;padding:10px 0;border-top:1px solid #355567}
h3,p{margin:0}
p,small{color:#a4bdcb}
small{display:block}
.warning{color:#ffb894}
</style>
