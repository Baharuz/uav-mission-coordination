<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import axios from 'axios'
import RunObservations from './RunObservations.vue'
import { formatTime, statusText } from '../utils/format'

const props = defineProps({
  api: { type: String, required: true },
  apiKey: { type: String, required: true },
  role: { type: String, default: '' },
  missions: { type: Array, default: () => [] },
  drones: { type: Array, default: () => [] },
  operators: { type: Array, default: () => [] },
  selectedMissionId: { type: [Number, String, null], default: null }
})

const emit = defineEmits(['select-mission', 'refresh-all'])

const canWrite = computed(() => props.role === 'operator' || props.role === 'admin')
const statusFilter = ref('all')
const showCreateForm = ref(false)

// Mission create form state
const newMissionName = ref('')
const newMissionCreator = ref('')
const newWaypoints = ref([])
const creating = ref(false)

// Selected mission detail state
const detailsLoading = ref(false)
const details = ref(null)
const historyScope = ref('selected')
const globalHistory = ref({ available: true, items: [], reason: null })
const globalHistoryLoading = ref(false)

// Assign drone form state
const assignDroneId = ref('')
const assignOperatorId = ref('')
const preflight = ref(null)
const preflightBusy = ref(false)
const preflightError = ref(false)
let flightRequest
const decisionText = { go: 'GO · Uçuşa uygun', caution: 'CAUTION · Dikkat', no_go: 'NO-GO · Uçuş engeli' }
const shortDecision = { go: 'Hava: GO', caution: 'Hava: DİKKAT', no_go: 'Hava: NO-GO' }

function candidateWeatherDecision(drone) {
  const weather = preflight.value?.weather
  if (!weather) return null
  const model = String(drone.model || '').trim().toLowerCase().replace(/[-_ ]+/g, ' ')
  const isWing = ['fixed wing', 'fixedwing', 'sabit kanat'].includes(model)
  const [windWarn, windLimit] = isWing ? [35, 50] : [25, 35]
  const [rainWarn, rainLimit] = isWing ? [1, 4] : [0.5, 2]
  const { windSpeedKmh: wind, precipitationMm: rain, weatherCode: code } = weather
  let level = 'go'
  const bump = next => {
    const rank = { go: 0, caution: 1, no_go: 2 }
    if (rank[next] > rank[level]) level = next
  }
  if (wind > windLimit) bump('no_go')
  else if (wind > windWarn) {
    bump('caution')
    if (drone.battery_percent < 40) bump('no_go')
  }
  if (rain > rainLimit) bump('no_go')
  else if (rain > rainWarn) bump('caution')
  if ((code >= 95 && code <= 99) || [56, 57, 66, 67, 85, 86].includes(code) || (code >= 71 && code <= 77)) bump('no_go')
  if (code >= 45 && code <= 48) bump('caution')
  return level
}

async function refreshPreflight(missionId = props.selectedMissionId) {
  flightRequest?.abort()
  const request = new AbortController()
  flightRequest = request
  preflightBusy.value = true
  preflightError.value = false
  try {
    const { data } = await axios.get(`${props.api}/api/missions/${missionId}/preflight`,
      { ...requestConfig(), signal: request.signal, timeout: 8500 })
    if (!request.signal.aborted) preflight.value = data
  } catch {
    if (!request.signal.aborted) {
      preflight.value = null
      preflightError.value = true
    }
  } finally {
    if (!request.signal.aborted) preflightBusy.value = false
  }
}

const actionBusy = ref(false)
const feedback = ref({ type: '', text: '' })

const filteredMissions = computed(() => {
  if (statusFilter.value === 'all') return props.missions
  return props.missions.filter(m => m.status === statusFilter.value)
})

const eligibleOperators = computed(() =>
  props.operators.filter(user => user.role === 'operator')
)

const activeMission = computed(() => {
  if (details.value?.mission) return details.value.mission
  return props.missions.find(m => Number(m.id) === Number(props.selectedMissionId)) || null
})

const displayedHistory = computed(() => {
  if (historyScope.value === 'all') return globalHistory.value
  return details.value?.history || { available: true, items: [], reason: null }
})

function requestConfig() {
  return { headers: { 'x-api-key': props.apiKey.trim() }, timeout: 5000 }
}

function setFeedback(type, text) {
  feedback.value = { type, text }
}

function addWaypointRow() {
  newWaypoints.value.push({ latitude: '41.008200', longitude: '28.978400', targetAltitudeM: '120' })
}

function removeWaypointRow(index) {
  newWaypoints.value.splice(index, 1)
}

async function fetchMissionDetails(missionId) {
  if (!missionId) {
    details.value = null
    return
  }
  detailsLoading.value = true
  try {
    const response = await axios.get(`${props.api}/api/missions/${missionId}/details`, requestConfig())
    if (Number(missionId) === Number(props.selectedMissionId)) details.value = response.data
  } catch (err) {
    setFeedback('error', err.response?.data?.error || 'Görev detayları yüklenemedi.')
  } finally {
    detailsLoading.value = false
  }
}

async function fetchGlobalHistory() {
  globalHistoryLoading.value = true
  try {
    const response = await axios.get(`${props.api}/api/mission-status-history`, requestConfig())
    globalHistory.value = response.data
  } catch {
    globalHistory.value = { available: false, items: [], reason: 'error' }
  } finally {
    globalHistoryLoading.value = false
  }
}

async function createMission() {
  if (!canWrite.value) return
  if (!newMissionName.value.trim() || !newMissionCreator.value) {
    setFeedback('error', 'Görev adı ve oluşturan kullanıcı zorunludur.')
    return
  }
  creating.value = true
  setFeedback('', '')
  try {
    const payload = {
      name: newMissionName.value.trim(),
      createdBy: Number(newMissionCreator.value),
      waypoints: newWaypoints.value.map(wp => ({
        latitude: Number(wp.latitude),
        longitude: Number(wp.longitude),
        targetAltitudeM: Number(wp.targetAltitudeM)
      }))
    }
    const response = await axios.post(`${props.api}/api/missions`, payload, requestConfig())
    const created = response.data
    newMissionName.value = ''
    newWaypoints.value = []
    showCreateForm.value = false
    setFeedback('success', `Görev #${created.id} (${created.name}) 'Planlandı' durumunda oluşturuldu.`)
    emit('refresh-all')
    emit('select-mission', created.id)
    await fetchMissionDetails(created.id)
  } catch (err) {
    setFeedback('error', err.response?.data?.error || 'Görev oluşturulamadı.')
  } finally {
    creating.value = false
  }
}

async function assignDrone() {
  if (!canWrite.value || !activeMission.value) return
  if (!assignDroneId.value || !assignOperatorId.value) {
    setFeedback('error', 'Lütfen bir İHA ve bir operatör seçin.')
    return
  }
  actionBusy.value = true
  setFeedback('', '')
  try {
    await axios.post(
      `${props.api}/api/missions/${activeMission.value.id}/assign`,
      { droneId: Number(assignDroneId.value), operatorId: Number(assignOperatorId.value) },
      requestConfig()
    )
    setFeedback('success', `assign_drone prosedürü tamamlandı: İHA #${assignDroneId.value} göreve atandı.`)
    assignDroneId.value = ''
    emit('refresh-all')
    await fetchMissionDetails(activeMission.value.id)
  } catch (err) {
    setFeedback('error', err.response?.data?.error || 'İHA ataması başarısız oldu.')
  } finally {
    actionBusy.value = false
  }
}

async function updateStatus(nextStatus, overrideWeather = false) {
  if (!canWrite.value || !activeMission.value) return
  const missionId = activeMission.value.id
  actionBusy.value = true
  flightRequest?.abort()
  preflightBusy.value = false
  setFeedback('', '')
  try {
    if (nextStatus === 'completed') {
      await axios.post(`${props.api}/api/missions/${activeMission.value.id}/complete`, {}, requestConfig())
      setFeedback('success', `complete_mission prosedürü çalıştırıldı: Görev #${activeMission.value.id} tamamlandı ve atanan İHA'lar hazır duruma alındı.`)
    } else {
      const { data } = await axios.patch(
        `${props.api}/api/missions/${activeMission.value.id}/status`,
        { status: nextStatus, ...(overrideWeather && { overrideWeather: true }) },
        { ...requestConfig(), timeout: 9000 }
      )
      const note = data.weatherOverridden ? ' Hava engeli yetkili onayıyla aşıldı ve uyarı kaydedildi.'
        : data.preflight?.weatherStatus === 'weather_unavailable' ? ' Hava verisi alınamadı. Koşulları sahada kontrol edin.' : ''
      setFeedback('success', `Görev #${data.id} durumu '${statusText[nextStatus] || nextStatus}' olarak güncellendi.${note}`)
    }
    emit('refresh-all')
    await Promise.all([
      fetchMissionDetails(activeMission.value.id),
      historyScope.value === 'all' ? fetchGlobalHistory() : Promise.resolve()
    ])
  } catch (err) {
    if (err.response?.data?.preflight && Number(props.selectedMissionId) === Number(missionId)) {
      preflight.value = err.response.data.preflight
      emit('refresh-all')
    }
    setFeedback('error', err.response?.data?.error || 'Görev durumu güncellenemedi.')
  } finally {
    actionBusy.value = false
  }
}

watch(
  () => props.operators,
  (list) => {
    if (!newMissionCreator.value && list.length) {
      newMissionCreator.value = String(list[0].id)
    }
    if (!assignOperatorId.value) {
      const op = list.find(u => u.role === 'operator')
      if (op) assignOperatorId.value = String(op.id)
    }
  },
  { immediate: true }
)

watch(
  () => props.selectedMissionId,
  (id) => {
    details.value = null
    if (id) fetchMissionDetails(id)
  },
  { immediate: true }
)

watch(
  () => props.missions,
  (list) => {
    if (!props.selectedMissionId && list.length) {
      emit('select-mission', list[0].id)
    }
  },
  { immediate: true }
)

watch(
  () => [props.selectedMissionId, activeMission.value?.status, activeMission.value?.drone_count,
    details.value?.assignments?.map(d => d.drone_id).join(',')],
  ([id, status]) => {
    flightRequest?.abort()
    preflight.value = null
    preflightError.value = false
    preflightBusy.value = false
    if (id && (status === 'planned' || status === 'active')) refreshPreflight(id)
  },
  { immediate: true }
)

function confirmWeatherOverride() {
  if (window.confirm('Hava koşulları uçuş sınırını aşıyor. Uyarı kaydına yetkili onayınız işlenecek. Görev başlatılsın mı?')) {
    updateStatus('active', true)
  }
}

watch(historyScope, (scope) => {
  if (scope === 'all') fetchGlobalHistory()
})

let flightTimer
onMounted(() => {
  flightTimer = setInterval(() => {
    const status = activeMission.value?.status
    if (props.selectedMissionId && (status === 'planned' || status === 'active') &&
        !preflightBusy.value && !actionBusy.value) refreshPreflight()
  }, 5 * 60 * 1000)
})
onUnmounted(() => {
  clearInterval(flightTimer)
  flightRequest?.abort()
})
</script>

<template>
  <div class="view-stack">
    <section class="toolbar-row">
      <div class="filter-tabs" role="tablist" aria-label="Görev durumu filtresi">
        <button
          v-for="tab in [
            { id: 'all', label: 'Tümü' },
            { id: 'planned', label: 'Planlandı' },
            { id: 'active', label: 'Aktif' },
            { id: 'completed', label: 'Tamamlandı' },
            { id: 'cancelled', label: 'İptal' }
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
        <button
          v-if="canWrite"
          type="button"
          class="primary-button"
          @click="showCreateForm = !showCreateForm"
        >
          {{ showCreateForm ? 'Formu kapat' : '+ Yeni görev oluştur' }}
        </button>
        <span v-else class="role-hint">Salt okunur görünüm (izleyici anahtarı)</span>
      </div>
    </section>

    <p v-if="feedback.text" class="feedback-banner" :class="feedback.type" role="status">
      {{ feedback.text }}
    </p>

    <section v-if="showCreateForm && canWrite" class="panel form-panel" aria-labelledby="create-mission-title">
      <div class="panel-heading">
        <div>
          <span class="panel-kicker">YENİ GÖREV PLANLAMA</span>
          <h2 id="create-mission-title">Görev oluştur</h2>
        </div>
        <span class="count-pill">Başlangıç: Planlandı</span>
      </div>
      <form class="panel-body form-grid" @submit.prevent="createMission">
        <div class="field">
          <label for="mission-name">Görev adı</label>
          <input
            id="mission-name"
            v-model="newMissionName"
            type="text"
            maxlength="120"
            placeholder="Örn: Güney sektör keşif uçuşu"
            required
          >
        </div>
        <div class="field">
          <label for="mission-creator">Oluşturan kullanıcı</label>
          <select id="mission-creator" v-model="newMissionCreator" required>
            <option disabled value="">Kullanıcı seçin</option>
            <option v-for="user in operators" :key="user.id" :value="String(user.id)">
              #{{ user.id }} · {{ user.display_name }} ({{ user.role }})
            </option>
          </select>
        </div>

        <div class="field field-full">
          <div class="subhead-row">
            <label>Rota noktaları (opsiyonel)</label>
            <button type="button" class="ghost-button compact" @click="addWaypointRow">+ Rota noktası ekle</button>
          </div>
          <div v-if="newWaypoints.length" class="waypoint-editor-list">
            <div v-for="(wp, index) in newWaypoints" :key="index" class="waypoint-editor-row">
              <span class="seq-badge">#{{ index + 1 }}</span>
              <input v-model="wp.latitude" type="number" step="0.000001" min="-90" max="90" placeholder="Enlem" required>
              <input v-model="wp.longitude" type="number" step="0.000001" min="-180" max="180" placeholder="Boylam" required>
              <input v-model="wp.targetAltitudeM" type="number" step="0.5" min="0" max="10000" placeholder="İrtifa (m)" required>
              <button type="button" class="ghost-button compact danger" @click="removeWaypointRow(index)">Kaldır</button>
            </div>
          </div>
          <p v-else class="muted-note">Görev oluşturulduktan sonra <code>assign_drone</code> ile uygun İHA atanabilir.</p>
        </div>

        <div class="form-actions field-full">
          <button type="submit" class="primary-button" :disabled="creating">
            {{ creating ? 'Oluşturuluyor…' : 'Görevi kaydet' }}
          </button>
          <button type="button" class="ghost-button" @click="showCreateForm = false">Vazgeç</button>
        </div>
      </form>
    </section>

    <div class="split-grid">
      <section class="panel" aria-labelledby="missions-list-heading">
        <div class="panel-heading">
          <div>
            <span class="panel-kicker">GÖREV LİSTESİ</span>
            <h2 id="missions-list-heading">Kayıtlı görevler</h2>
          </div>
          <span class="count-pill">{{ filteredMissions.length }} görev</span>
        </div>

        <div v-if="filteredMissions.length" class="mission-list">
          <button
            v-for="mission in filteredMissions"
            :key="mission.id"
            type="button"
            class="mission-row selectable-row"
            :class="{ selected: Number(mission.id) === Number(selectedMissionId) }"
            @click="emit('select-mission', mission.id)"
          >
            <div class="mission-symbol">◎</div>
            <div class="mission-main">
              <h3>{{ mission.name }}</h3>
              <p>
                Görev #{{ mission.id }} · {{ mission.drone_count }} İHA · {{ mission.waypoint_count }} rota noktası
                <template v-if="mission.duration_minutes != null"> · {{ mission.duration_minutes }} dk</template>
              </p>
            </div>
            <div class="mission-end">
              <span class="status" :class="mission.status">{{ statusText[mission.status] || mission.status }}</span>
              <small>{{ formatTime(mission.created_at) }}</small>
            </div>
          </button>
        </div>
        <p v-else class="empty-state">Seçili filtreye uygun görev bulunamadı.</p>
      </section>

      <div class="detail-stack">
        <section class="panel" aria-labelledby="mission-detail-heading">
          <div class="panel-heading">
            <div>
              <span class="panel-kicker">GÖREV YÖNETİMİ</span>
              <h2 id="mission-detail-heading">
                {{ activeMission ? `#${activeMission.id} · ${activeMission.name}` : 'Görev seçin' }}
              </h2>
            </div>
            <span v-if="activeMission" class="status" :class="activeMission.status">
              {{ statusText[activeMission.status] || activeMission.status }}
            </span>
          </div>

          <div v-if="activeMission" class="panel-body detail-sections">
            <div class="kv-grid">
              <div class="kv-item"><span>Oluşturan</span><strong>{{ activeMission.created_by_name || `#${activeMission.created_by || '—'}` }}</strong></div>
              <div class="kv-item"><span>Oluşturulma</span><strong>{{ formatTime(activeMission.created_at) }}</strong></div>
              <div class="kv-item"><span>Başlangıç</span><strong>{{ formatTime(activeMission.started_at) }}</strong></div>
              <div class="kv-item"><span>Tamamlanma</span><strong>{{ formatTime(activeMission.completed_at) }}</strong></div>
            </div>

            <section v-if="activeMission.status === 'planned' || activeMission.status === 'active'" class="sub-card preflight" aria-live="polite">
              <div class="subhead-row">
                <strong>{{ activeMission.status === 'active' ? 'Aktif görev bölge havası' : 'Uçuş öncesi hava kontrolü' }}</strong>
                <button type="button" class="ghost-button" :disabled="preflightBusy || actionBusy" @click="refreshPreflight()">Yenile</button>
              </div>
              <p v-if="preflightBusy">Hava koşulları kontrol ediliyor…</p>
              <p v-else-if="preflightError">Kontrol yüklenemedi. {{ activeMission.status === 'planned' ? 'Başlatma sırasında tekrar değerlendirilecek.' : 'Tekrar deneyin.' }}</p>
              <template v-else-if="preflight">
                <p class="muted-note">
                  {{ preflight.point.source === 'waypoint' ? 'İlk rota noktası' : 'Manisa (varsayılan)' }}
                  · {{ preflight.point.latitude }}, {{ preflight.point.longitude }} · Hedef {{ preflight.point.targetAltitudeM }} m
                </p>
                <p v-if="preflight.weather">
                  {{ preflight.weather.windHeightM }} m seviyesinde rüzgâr {{ preflight.weather.windSpeedKmh }} km/sa
                  · Yağış {{ preflight.weather.precipitationMm }} mm · {{ preflight.weather.condition }}
                  · {{ formatTime(preflight.weather.observedAt) }}
                </p>
                <p v-else>Hava verisine ulaşılamıyor. Kalkış öncesinde koşulları yerinde kontrol edin.</p>
                <p v-if="activeMission.status === 'active' && preflight.decision === 'no_go'" class="feedback-banner error">
                  Aktif görev bölgesinde hava koşulları uçuş sınırını aşıyor. Görevi sonlandırmayı veya iptal etmeyi değerlendirin.
                </p>
                <p v-if="!preflight.vehicles.length" class="muted-note">Araç bazlı karar için göreve İHA atayın.</p>
                <div v-for="vehicle in preflight.vehicles" :key="vehicle.droneId" class="flight-check" :class="vehicle.decision">
                  <strong>{{ vehicle.serialNumber }} · {{ vehicle.model }} · Pil %{{ vehicle.batteryPercent }}</strong>
                  <b>{{ decisionText[vehicle.decision] }}</b>
                  <ul><li v-for="reason in vehicle.reasons" :key="reason">{{ reason }}</li></ul>
                </div>
              </template>
            </section>

            <div class="action-bar">
              <template v-if="canWrite">
                <button
                  v-if="activeMission.status === 'planned'"
                  type="button"
                  class="primary-button"
                  :disabled="actionBusy"
                  @click="updateStatus('active')"
                >
                  ▶ Görevi başlat (Aktif)
                </button>
                <button v-if="activeMission.status === 'planned' && preflight?.decision === 'no_go'"
                  type="button" class="ghost-button danger" :disabled="actionBusy || preflightBusy"
                  @click="confirmWeatherOverride">Hava engelini onayla ve başlat</button>
                <button
                  v-if="activeMission.status === 'active'"
                  type="button"
                  class="primary-button"
                  :disabled="actionBusy"
                  @click="updateStatus('completed')"
                >
                  ✓ Görevi tamamla (complete_mission)
                </button>
                <button
                  v-if="activeMission.status === 'planned' || activeMission.status === 'active'"
                  type="button"
                  class="ghost-button danger"
                  :disabled="actionBusy"
                  @click="updateStatus('cancelled')"
                >
                  ✕ Görevi iptal et
                </button>
                <span v-if="activeMission.status === 'completed' || activeMission.status === 'cancelled'" class="muted-note">
                  Bu görev sonlandırılmıştır.
                </span>
              </template>
              <span v-else class="muted-note">Durum güncelleme ve İHA atama için operatör veya yönetici anahtarı gerekir.</span>
            </div>

            <div v-if="canWrite" class="sub-card">
              <div class="subhead-row">
                <div>
                  <span class="panel-kicker">STORED PROCEDURE</span>
                  <h3>Göreve İHA ata (<code>assign_drone</code>)</h3>
                </div>
                <span class="count-pill">{{ activeMission.status === 'planned' ? 'Atamaya açık' : 'Yalnızca Planlandı' }}</span>
              </div>
              <form class="inline-form" @submit.prevent="assignDrone">
                <div class="field">
                  <label for="assign-drone-select">Hava aracı</label>
                  <select id="assign-drone-select" v-model="assignDroneId" required>
                    <option disabled value="">İHA seçin</option>
                    <option v-for="drone in drones" :key="drone.id" :value="String(drone.id)">
                      {{ drone.name }} ({{ drone.serial_number }} · {{ drone.model }}) · {{ statusText[drone.status] || drone.status }} · %{{ drone.battery_percent }}
                      {{ drone.available ? '✓ Uygun' : '— Uygun değil' }}{{ candidateWeatherDecision(drone) ? ` · ${shortDecision[candidateWeatherDecision(drone)]}` : '' }}
                    </option>
                  </select>
                </div>
                <div class="field">
                  <label for="assign-operator-select">Operatör</label>
                  <select id="assign-operator-select" v-model="assignOperatorId" required>
                    <option disabled value="">Operatör seçin</option>
                    <option v-for="op in eligibleOperators" :key="op.id" :value="String(op.id)">
                      #{{ op.id }} · {{ op.display_name }} (operator)
                    </option>
                  </select>
                </div>
                <button
                  type="submit"
                  class="primary-button"
                  :disabled="actionBusy || activeMission.status !== 'planned'"
                >
                  İHA ata
                </button>
              </form>
              <p v-if="!eligibleOperators.length" class="muted-note">
                Sistemde <code>operator</code> rolünde kullanıcı bulunamadı.
              </p>
            </div>

            <div class="sub-card">
              <div class="subhead-row">
                <h3>Atanan İHA'lar</h3>
                <span class="count-pill">{{ details?.assignments?.length || 0 }} kayıt</span>
              </div>
              <div v-if="detailsLoading" class="muted-note">Yükleniyor…</div>
              <div v-else-if="details?.assignments?.length" class="mini-list">
                <div v-for="item in details.assignments" :key="`${item.mission_id}-${item.drone_id}`" class="mini-row">
                  <div>
                    <strong>{{ item.drone_name }}</strong>
                    <small>{{ item.serial_number }} · Operatör: {{ item.operator_name }}</small>
                  </div>
                  <div class="mini-row-end">
                    <span class="status" :class="item.drone_status">{{ statusText[item.drone_status] || item.drone_status }}</span>
                    <small>{{ formatTime(item.assigned_at) }}</small>
                  </div>
                </div>
              </div>
              <p v-else class="muted-note">Bu göreve henüz İHA atanmamış.</p>
            </div>

            <div v-if="details?.waypoints?.length" class="sub-card">
              <div class="subhead-row">
                <h3>Rota noktaları</h3>
                <span class="count-pill">{{ details.waypoints.length }} nokta</span>
              </div>
              <div class="mini-list">
                <div v-for="wp in details.waypoints" :key="wp.id" class="mini-row">
                  <div>
                    <strong>Nokta #{{ wp.sequence_no }}</strong>
                    <small>{{ Number(wp.latitude).toFixed(5) }}, {{ Number(wp.longitude).toFixed(5) }}</small>
                  </div>
                  <span class="count-pill">{{ wp.target_altitude_m }} m</span>
                </div>
              </div>
            </div>
          </div>
          <p v-else class="empty-state">Detaylarını görmek ve yönetmek için soldan bir görev seçin.</p>
        </section>

        <section class="panel" aria-labelledby="history-heading">
          <div class="panel-heading">
            <div>
              <span class="panel-kicker">TRIGGER DENETİM İZİ · mission_status_history</span>
              <h2 id="history-heading">Görev durum geçmişi</h2>
            </div>
            <div class="filter-tabs compact">
              <button
                type="button"
                class="pill-button"
                :class="{ active: historyScope === 'selected' }"
                @click="historyScope = 'selected'"
              >
                Seçili görev
              </button>
              <button
                type="button"
                class="pill-button"
                :class="{ active: historyScope === 'all' }"
                @click="historyScope = 'all'"
              >
                Tüm görevler
              </button>
            </div>
          </div>

          <div class="panel-body">
            <div v-if="globalHistoryLoading && historyScope === 'all'" class="muted-note">Geçmiş yükleniyor…</div>
            <div v-else-if="!displayedHistory.available" class="info-banner">
              <strong><code>mission_status_history</code> tablosu bu veritabanında henüz etkin değil.</strong>
              <p>
                Durum geçişlerinin otomatik trigger ile kaydedilmesi için
                <code>database/008_mission_status_history.sql</code> dosyasını veritabanına uygulayın.
              </p>
            </div>
            <div v-else-if="displayedHistory.items.length" class="timeline">
              <article v-for="entry in displayedHistory.items" :key="entry.id" class="timeline-row">
                <span class="timeline-dot"></span>
                <div class="timeline-content">
                  <div class="timeline-top">
                    <strong>Görev #{{ entry.mission_id }} · {{ entry.mission_name }}</strong>
                    <small>{{ formatTime(entry.changed_at, true) }}</small>
                  </div>
                  <div class="transition-line">
                    <span class="status" :class="entry.old_status">{{ statusText[entry.old_status] || entry.old_status || 'Başlangıç' }}</span>
                    <span class="arrow">→</span>
                    <span class="status" :class="entry.new_status">{{ statusText[entry.new_status] || entry.new_status }}</span>
                  </div>
                </div>
              </article>
            </div>
            <p v-else class="muted-note">
              Henüz kaydedilmiş durum değişikliği yok. Bir görevi başlattığınızda veya tamamladığınızda geçişler burada görünür.
            </p>
          </div>
        </section>
      </div>
    </div>
    <RunObservations v-if="selectedMissionId" :api="api" :api-key="apiKey" :mission-id="selectedMissionId" />
  </div>
</template>

<style scoped>
.preflight { display: grid; gap: 0.75rem; }
.preflight p, .flight-check ul { margin: 0; }
.flight-check {
  display: grid;
  gap: 0.35rem;
  border-left: 3px solid var(--signal);
  background: rgba(15, 26, 44, 0.7);
  border-radius: 0 9px 9px 0;
  padding: 0.65rem 0.95rem;
}
.flight-check b { color: var(--signal); font-size: 12.5px; }
.flight-check ul { padding-inline-start: 1.2rem; font-size: 12px; color: var(--text-secondary); }
.flight-check.go { --signal: #34d399; }
.flight-check.caution { --signal: #fbbf24; }
.flight-check.no_go { --signal: #fb7185; }
</style>
