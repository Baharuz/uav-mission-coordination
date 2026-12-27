<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import { formatTime, severityText } from '../utils/format'

const props = defineProps({
  api: { type: String, required: true },
  apiKey: { type: String, required: true },
  role: { type: String, default: '' },
  selectedAlertId: { type: [Number, String, null], default: null }
})

const emit = defineEmits(['select-alert', 'refresh-all', 'open-drone', 'open-mission'])

const canWrite = computed(() => props.role === 'operator' || props.role === 'admin')
const statusFilter = ref('open')
const severityFilter = ref('all')
const searchQuery = ref('')
const loading = ref(false)
const resolving = ref(false)
const alertItems = ref([])
const feedback = ref({ type: '', text: '' })

const filteredAlerts = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()
  if (!query) return alertItems.value
  return alertItems.value.filter((item) =>
    [item.drone_name, item.drone_serial, item.mission_name, item.message]
      .filter(Boolean)
      .some((field) => String(field).toLowerCase().includes(query))
  )
})

const selectedAlert = computed(() =>
  filteredAlerts.value.find((a) => Number(a.id) === Number(props.selectedAlertId)) ||
  alertItems.value.find((a) => Number(a.id) === Number(props.selectedAlertId)) ||
  null
)

const counts = computed(() => ({
  total: alertItems.value.length,
  open: alertItems.value.filter((a) => !a.resolved_at).length,
  resolved: alertItems.value.filter((a) => Boolean(a.resolved_at)).length,
  critical: alertItems.value.filter((a) => a.severity === 'critical').length
}))

async function fetchAlerts() {
  loading.value = true
  try {
    const params = { status: statusFilter.value }
    if (severityFilter.value !== 'all') params.severity = severityFilter.value
    const response = await axios.get(`${props.api}/api/alerts`, {
      params,
      headers: { 'x-api-key': props.apiKey.trim() },
      timeout: 5000
    })
    alertItems.value = response.data || []
    if (alertItems.value.length && !alertItems.value.some((a) => Number(a.id) === Number(props.selectedAlertId))) {
      emit('select-alert', alertItems.value[0].id)
    }
  } catch (err) {
    feedback.value = { type: 'error', text: err.response?.data?.error || 'Uyarı listesi alınamadı.' }
  } finally {
    loading.value = false
  }
}

async function resolveAlert(alert) {
  if (!canWrite.value || !alert || alert.resolved_at) return
  resolving.value = true
  feedback.value = { type: '', text: '' }
  try {
    await axios.post(
      `${props.api}/api/alerts/${alert.id}/resolve`,
      {},
      { headers: { 'x-api-key': props.apiKey.trim() }, timeout: 5000 }
    )
    feedback.value = { type: 'success', text: `Uyarı #${alert.id} çözüldü olarak işaretlendi.` }
    await fetchAlerts()
    emit('refresh-all')
  } catch (err) {
    feedback.value = { type: 'error', text: err.response?.data?.error || 'Uyarı güncellenemedi.' }
  } finally {
    resolving.value = false
  }
}

watch([statusFilter, severityFilter], () => {
  fetchAlerts()
})

onMounted(() => {
  fetchAlerts()
})
</script>

<template>
  <div class="view-stack">
    <section class="metrics" aria-label="Uyarı özeti">
      <article class="metric">
        <div class="metric-label">GÖRÜNTÜLENEN <span>△</span></div>
        <strong>{{ counts.total }}</strong>
        <p>Aktif filtre sonucu</p>
      </article>
      <article class="metric alert-metric">
        <div class="metric-label">AÇIK UYARI <span>!</span></div>
        <strong>{{ counts.open }}</strong>
        <p>Müdahale bekleyen</p>
      </article>
      <article class="metric">
        <div class="metric-label">ÇÖZÜLDÜ <span>✓</span></div>
        <strong>{{ counts.resolved }}</strong>
        <p>Kapatılmış uyarı</p>
      </article>
      <article class="metric alert-metric">
        <div class="metric-label">KRİTİK SEVİYE <span>◈</span></div>
        <strong>{{ counts.critical }}</strong>
        <p>Yüksek öncelikli</p>
      </article>
    </section>

    <section class="toolbar-row">
      <div class="filter-group">
        <div class="filter-tabs" role="tablist" aria-label="Uyarı durumu filtresi">
          <button
            v-for="tab in [
              { id: 'open', label: 'Açık' },
              { id: 'resolved', label: 'Çözüldü' },
              { id: 'all', label: 'Tümü' }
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

        <div class="filter-tabs" role="tablist" aria-label="Şiddet filtresi">
          <button
            v-for="sev in [
              { id: 'all', label: 'Tüm şiddetler' },
              { id: 'critical', label: 'Kritik' },
              { id: 'warning', label: 'Uyarı' },
              { id: 'info', label: 'Bilgi' }
            ]"
            :key="sev.id"
            type="button"
            class="pill-button"
            :class="{ active: severityFilter === sev.id }"
            @click="severityFilter = sev.id"
          >
            {{ sev.label }}
          </button>
        </div>
      </div>

      <div class="toolbar-actions">
        <input
          v-model="searchQuery"
          type="search"
          class="search-input"
          placeholder="İHA veya mesaj ara…"
          aria-label="Uyarı arama"
        >
        <button type="button" class="ghost-button" :disabled="loading" @click="fetchAlerts">
          {{ loading ? '…' : '↻ Yenile' }}
        </button>
      </div>
    </section>

    <p v-if="feedback.text" class="feedback-banner" :class="feedback.type" role="status">
      {{ feedback.text }}
    </p>

    <div class="split-grid">
      <section class="panel" aria-labelledby="alerts-list-heading">
        <div class="panel-heading">
          <div>
            <span class="panel-kicker">UYARI KAYITLARI</span>
            <h2 id="alerts-list-heading">Uyarı listesi</h2>
          </div>
          <span class="count-pill">{{ filteredAlerts.length }} kayıt</span>
        </div>

        <div v-if="filteredAlerts.length" class="alert-list">
          <button
            v-for="alert in filteredAlerts"
            :key="alert.id"
            type="button"
            class="alert-row selectable-row"
            :class="[alert.severity, { selected: Number(alert.id) === Number(selectedAlertId) }]"
            @click="emit('select-alert', alert.id)"
          >
            <span class="alert-icon">{{ alert.resolved_at ? '✓' : '!' }}</span>
            <div>
              <div class="alert-top">
                <strong>#{{ alert.id }} · {{ alert.drone_name }}</strong>
                <div class="badge-group">
                  <span>{{ severityText[alert.severity] || alert.severity }}</span>
                  <span class="status" :class="alert.resolved_at ? 'completed' : 'maintenance'">
                    {{ alert.resolved_at ? 'Çözüldü' : 'Açık' }}
                  </span>
                </div>
              </div>
              <p>{{ alert.message }}</p>
              <small>{{ formatTime(alert.raised_at, true) }}</small>
            </div>
          </button>
        </div>
        <p v-else class="empty-state">Seçili filtrelere uygun uyarı bulunamadı.</p>
      </section>

      <section class="panel" aria-labelledby="alert-detail-heading">
        <div class="panel-heading">
          <div>
            <span class="panel-kicker">UYARI DETAYI</span>
            <h2 id="alert-detail-heading">
              {{ selectedAlert ? `Uyarı #${selectedAlert.id}` : 'Uyarı seçin' }}
            </h2>
          </div>
          <div v-if="selectedAlert" class="badge-group">
            <span class="status" :class="selectedAlert.severity === 'critical' ? 'cancelled' : selectedAlert.severity === 'warning' ? 'maintenance' : 'idle'">
              {{ severityText[selectedAlert.severity] || selectedAlert.severity }}
            </span>
            <span class="status" :class="selectedAlert.resolved_at ? 'completed' : 'active'">
              {{ selectedAlert.resolved_at ? 'Çözüldü' : 'Açık' }}
            </span>
          </div>
        </div>

        <div v-if="selectedAlert" class="panel-body detail-sections">
          <div class="sub-card">
            <span class="panel-kicker">UYARI MESAJI</span>
            <p class="alert-detail-message">{{ selectedAlert.message }}</p>
          </div>

          <div class="kv-grid">
            <div class="kv-item">
              <span>İlgili İHA</span>
              <strong>{{ selectedAlert.drone_name }} ({{ selectedAlert.drone_serial || `#${selectedAlert.drone_id}` }})</strong>
            </div>
            <div class="kv-item">
              <span>İlgili Görev</span>
              <strong>{{ selectedAlert.mission_name ? `#${selectedAlert.mission_id} · ${selectedAlert.mission_name}` : 'Bağımsız telemetri uyarısı' }}</strong>
            </div>
            <div class="kv-item">
              <span>Oluşturulma zamanı</span>
              <strong>{{ formatTime(selectedAlert.raised_at, true) }}</strong>
            </div>
            <div class="kv-item">
              <span>Çözüm zamanı</span>
              <strong>{{ selectedAlert.resolved_at ? formatTime(selectedAlert.resolved_at, true) : 'Henüz çözülmedi' }}</strong>
            </div>
          </div>

          <div class="action-bar">
            <button
              v-if="canWrite && !selectedAlert.resolved_at"
              type="button"
              class="primary-button"
              :disabled="resolving"
              @click="resolveAlert(selectedAlert)"
            >
              {{ resolving ? 'İşaretleniyor…' : '✓ Uyarıyı çözüldü olarak işaretle' }}
            </button>
            <span v-else-if="selectedAlert.resolved_at" class="muted-note">
              Bu uyarı {{ formatTime(selectedAlert.resolved_at, true) }} tarihinde çözüldü.
            </span>
            <span v-else class="muted-note">
              Uyarıyı kapatmak için operatör veya yönetici anahtarı gerekir.
            </span>
          </div>

          <div class="action-bar secondary-links">
            <button type="button" class="ghost-button compact" @click="emit('open-drone', selectedAlert.drone_id)">
              ◇ İHA detayına git
            </button>
            <button
              v-if="selectedAlert.mission_id"
              type="button"
              class="ghost-button compact"
              @click="emit('open-mission', selectedAlert.mission_id)"
            >
              ◎ Görev detayına git
            </button>
          </div>
        </div>
        <p v-else class="empty-state">Detaylarını görmek ve aksiyon almak için soldan bir uyarı seçin.</p>
      </section>
    </div>
  </div>
</template>
