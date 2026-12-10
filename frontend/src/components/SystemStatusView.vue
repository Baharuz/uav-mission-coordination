<script setup>
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'
import { formatTime, healthStatusText, statusText } from '../utils/format'

const props = defineProps({
  api: { type: String, required: true },
  apiKey: { type: String, required: true }
})

const loading = ref(false)
const error = ref('')
const report = ref(null)

const componentStatusMap = computed(() => {
  const map = new Map()
  for (const comp of report.value?.components || []) {
    map.set(comp.id, comp.status)
  }
  return map
})

const summary = computed(() => report.value?.summary || { total: 6, online: 0, degraded: 0, offline: 0 })

function nodeStatus(componentId) {
  return componentStatusMap.value.get(componentId) || 'offline'
}

async function fetchStatus() {
  loading.value = true
  error.value = ''
  try {
    const response = await axios.get(`${props.api}/api/system/status`, {
      headers: { 'x-api-key': props.apiKey.trim() },
      timeout: 7000
    })
    report.value = response.data
  } catch (err) {
    error.value = err.response?.data?.error || 'Sistem durumu bilgisi alınamadı.'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  fetchStatus()
})
</script>

<template>
  <div class="view-stack">
    <section class="toolbar-row">
      <div class="soa-banner-text">
        <span class="panel-kicker">SOA & ESB CANLI MİMARİ GÖRÜNÜMÜ</span>
        <p class="muted-note">
          Tüm kontroller API Gateway üzerinden güvenli sunucu-tarafı yoklamalarla (zaman aşımı 1,5 sn, kimlik bilgisi sızdırmadan) yürütülür.
        </p>
      </div>
      <div class="toolbar-actions">
        <span v-if="report?.checkedAt" class="updated">Son kontrol: {{ formatTime(report.checkedAt, true) }}</span>
        <button type="button" class="primary-button" :disabled="loading" @click="fetchStatus">
          {{ loading ? 'Kontrol ediliyor…' : '↻ Durumu kontrol et' }}
        </button>
      </div>
    </section>

    <p v-if="error" class="feedback-banner error" role="alert">{{ error }}</p>

    <section class="metrics" aria-label="SOA bileşen özeti">
      <article class="metric">
        <div class="metric-label">TOPLAM BİLEŞEN <span>❖</span></div>
        <strong>{{ summary.total }}</strong>
        <p>İzlenen SOA / ESB servisi</p>
      </article>
      <article class="metric">
        <div class="metric-label">ÇEVRİMİÇİ <span>●</span></div>
        <strong>{{ summary.online }}</strong>
        <p>Doğrulanan canlı servis</p>
      </article>
      <article class="metric alert-metric">
        <div class="metric-label">KISMİ / BEKLEMEDE <span>◐</span></div>
        <strong>{{ summary.degraded }}</strong>
        <p>Paylaşılan port veya kısmi erişim</p>
      </article>
      <article class="metric alert-metric">
        <div class="metric-label">ÇEVRİMDIŞI <span>○</span></div>
        <strong>{{ summary.offline }}</strong>
        <p>Başlatılmamış isteğe bağlı servis</p>
      </article>
    </section>

    <section class="panel" aria-labelledby="soa-components-heading">
      <div class="panel-heading">
        <div>
          <span class="panel-kicker">SERVİS SAĞLIK KONTROLÜ</span>
          <h2 id="soa-components-heading">SOA & Entegrasyon bileşenleri</h2>
        </div>
        <span class="count-pill">{{ report?.components?.length || 0 }} bileşen</span>
      </div>

      <div v-if="report?.components?.length" class="soa-grid">
        <article v-for="comp in report.components" :key="comp.id" class="soa-card" :class="comp.status">
          <div class="soa-card-top">
            <div>
              <span class="panel-kicker">{{ comp.category }}</span>
              <h3>{{ comp.name }}</h3>
            </div>
            <span class="health-badge" :class="comp.status">
              <i></i>{{ healthStatusText[comp.status] || comp.status }}
            </span>
          </div>

          <div class="protocol-row">
            <span class="protocol-tag">{{ comp.protocol }}</span>
            <span v-if="comp.latencyMs != null" class="latency-tag">{{ comp.latencyMs }} ms</span>
          </div>

          <p class="soa-detail">{{ comp.detail }}</p>

          <dl class="soa-meta">
            <div>
              <dt>Uç nokta</dt>
              <dd><code>{{ comp.endpoint }}</code></dd>
            </div>
            <div>
              <dt>Depo yolu</dt>
              <dd><code>{{ comp.repoPath }}</code></dd>
            </div>
            <div v-for="(val, key) in comp.meta" :key="key">
              <dt>{{ key }}</dt>
              <dd>{{ val }}</dd>
            </div>
          </dl>
        </article>
      </div>
      <p v-else class="empty-state">
        {{ loading ? 'Bileşen durumları kontrol ediliyor…' : 'Henüz sistem durumu verisi yok.' }}
      </p>
    </section>

    <section class="panel" aria-labelledby="soa-flows-heading">
      <div class="panel-heading">
        <div>
          <span class="panel-kicker">ENTERPRISE INTEGRATION PATTERNS · ESB</span>
          <h2 id="soa-flows-heading">Servisler arası iletişim akışları</h2>
        </div>
        <span class="count-pill">{{ report?.flows?.length || 0 }} akış</span>
      </div>

      <div v-if="report?.flows?.length" class="flow-list">
        <article v-for="flow in report.flows" :key="flow.id" class="flow-card">
          <div class="flow-header">
            <div>
              <h3>{{ flow.title }}</h3>
              <p class="flow-subtitle">{{ flow.subtitle }}</p>
            </div>
            <span class="health-badge" :class="flow.status">
              <i></i>{{ healthStatusText[flow.status] || flow.status }}
            </span>
          </div>

          <div class="flow-pipeline" role="list" :aria-label="flow.title">
            <template v-for="(step, idx) in flow.steps" :key="`${flow.id}-${idx}`">
              <div
                class="flow-node"
                :class="[nodeStatus(step.componentId), { 'error-branch': step.isErrorBranch }]"
                role="listitem"
              >
                <div class="flow-node-top">
                  <span class="node-dot" :class="nodeStatus(step.componentId)"></span>
                  <strong>{{ step.label }}</strong>
                </div>
                <small>{{ step.protocol }}</small>
              </div>
              <span v-if="idx < flow.steps.length - 1" class="flow-arrow" aria-hidden="true">
                {{ flow.steps[idx + 1]?.isErrorBranch ? '⇢' : '→' }}
              </span>
            </template>
          </div>

          <p class="flow-description">{{ flow.description }}</p>
        </article>
      </div>
    </section>

    <div class="split-grid">
      <section class="panel" aria-labelledby="grpc-live-heading">
        <div class="panel-heading">
          <div>
            <span class="panel-kicker">CANLI gRPC · TelemetryService.GetDrones</span>
            <h2 id="grpc-live-heading">gRPC telemetri yanıtı</h2>
          </div>
          <span class="count-pill">{{ report?.grpcDrones?.length || 0 }} İHA</span>
        </div>

        <div v-if="report?.grpcDrones?.length" class="table-wrap">
          <table class="compact-table">
            <thead>
              <tr>
                <th>İHA</th>
                <th>DURUM</th>
                <th>BATARYA</th>
                <th>İRTİFA</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="drone in report.grpcDrones" :key="drone.id">
                <td>
                  <span class="drone-icon">◇</span>
                  <span class="drone-name">{{ drone.name }}<small>ID #{{ drone.id }}</small></span>
                </td>
                <td><span class="status" :class="drone.status">{{ statusText[drone.status] || drone.status }}</span></td>
                <td>{{ drone.battery }}%</td>
                <td>{{ drone.altitude }} m</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="empty-state">
          gRPC telemetri servisi çevrimdışı. Canlı <code>GetDrones</code> yanıtını görmek için
          <code>node services/telemetry-service/server.js</code> komutunu çalıştırın.
        </p>
      </section>

      <section class="panel" aria-labelledby="protocol-matrix-heading">
        <div class="panel-heading">
          <div>
            <span class="panel-kicker">SUNUM ÖZETİ</span>
            <h2 id="protocol-matrix-heading">Protokol & güvenlik matrisi</h2>
          </div>
          <span class="count-pill">SOA Mimarisi</span>
        </div>
        <div class="table-wrap">
          <table class="compact-table">
            <thead>
              <tr>
                <th>KATMAN</th>
                <th>PROTOKOL</th>
                <th>GÜVENLİK / HATA YÖNETİMİ</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><strong>REST API Gateway</strong></td>
                <td>HTTP / JSON (:3000)</td>
                <td>Rol anahtarları (<code>x-api-key</code>), <code>timingSafeEqual</code></td>
              </tr>
              <tr>
                <td><strong>gRPC Telemetri</strong></td>
                <td>gRPC / HTTP/2 (:50051)</td>
                <td>Protobuf sözleşmesi, 3 sn deadline</td>
              </tr>
              <tr>
                <td><strong>SOAP & WSDL / UDDI</strong></td>
                <td>SOAP 1.1 / WSDL 1.1 / UDDI v3</td>
                <td>XSD doğrulama, SOAP Fault, kökene izin kontrolü</td>
              </tr>
              <tr>
                <td><strong>RabbitMQ Kuyruk</strong></td>
                <td>AMQP 0-9-1 (:5672)</td>
                <td>Manuel ACK, publisher confirms, DLX / Dead-Letter Queue</td>
              </tr>
              <tr>
                <td><strong>Apache Camel ESB</strong></td>
                <td>EIP (SOAP↔REST, AMQP→HTTP)</td>
                <td><code>x-api-key</code> iletimi, SOAP Fault &amp; DLQ yönlendirme</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </div>
</template>
