<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import { roleText } from '../utils/format'

const props = defineProps({
  api: { type: String, required: true },
  apiKey: { type: String, required: true },
  role: { type: String, default: '' }
})

const users = ref([])
const loading = ref(false)
const error = ref('')
const isAdmin = computed(() => props.role === 'admin')

const roleCounts = computed(() => ({
  total: users.value.length,
  admin: users.value.filter((u) => u.role === 'admin').length,
  operator: users.value.filter((u) => u.role === 'operator').length,
  viewer: users.value.filter((u) => u.role === 'viewer').length
}))

async function fetchUsers() {
  if (!isAdmin.value) {
    users.value = []
    return
  }
  loading.value = true
  error.value = ''
  try {
    const response = await axios.get(`${props.api}/api/users`, {
      headers: { 'x-api-key': props.apiKey.trim() },
      timeout: 5000
    })
    users.value = response.data || []
  } catch (err) {
    if (err.response?.status === 403) {
      error.value = 'Bu görünüm yalnızca yönetici (admin) erişim anahtarı ile kullanılabilir.'
    } else {
      error.value = err.response?.data?.error || 'Kullanıcı listesi alınamadı.'
    }
  } finally {
    loading.value = false
  }
}

watch(isAdmin, (allowed) => {
  if (allowed) fetchUsers()
})

onMounted(() => {
  if (isAdmin.value) fetchUsers()
})
</script>

<template>
  <div class="view-stack">
    <section v-if="!isAdmin" class="panel restricted-panel" aria-labelledby="admin-gate-title">
      <div class="panel-body restricted-body">
        <div class="restricted-icon">◉</div>
        <div>
          <div class="eyebrow">YETKİ KISITLAMASI · HTTP 403</div>
          <h2 id="admin-gate-title">Yönetici (admin) erişimi gerekli</h2>
          <p>
            <code>GET /api/users</code> uç noktası ve PostgreSQL <code>v_users_masked</code> görünümü
            yalnızca <strong>admin</strong> anahtarıyla erişime açıktır.
          </p>
          <p class="muted-note">
            Mevcut oturum rolünüz: <strong>{{ roleText[role] || role || 'Bilinmiyor' }}</strong>.
            Maskeli kullanıcı listesini incelemek için üst çubuktan çıkış yapıp yönetici anahtarı ile bağlanabilirsiniz.
          </p>
        </div>
      </div>
    </section>

    <template v-else>
      <section class="metrics" aria-label="Kullanıcı rol özeti">
        <article class="metric">
          <div class="metric-label">TOPLAM KULLANICI <span>◉</span></div>
          <strong>{{ roleCounts.total }}</strong>
          <p><code>v_users_masked</code> kaydı</p>
        </article>
        <article class="metric">
          <div class="metric-label">YÖNETİCİ <span>◈</span></div>
          <strong>{{ roleCounts.admin }}</strong>
          <p>Tam yetkili rol</p>
        </article>
        <article class="metric">
          <div class="metric-label">OPERATÖR <span>◎</span></div>
          <strong>{{ roleCounts.operator }}</strong>
          <p>Görev & atama yetkisi</p>
        </article>
        <article class="metric">
          <div class="metric-label">İZLEYİCİ <span>◫</span></div>
          <strong>{{ roleCounts.viewer }}</strong>
          <p>Salt okunur erişim</p>
        </article>
      </section>

      <p v-if="error" class="feedback-banner error" role="alert">{{ error }}</p>

      <section class="panel" aria-labelledby="users-table-heading">
        <div class="panel-heading">
          <div>
            <span class="panel-kicker">VERİ GİZLİLİĞİ · v_users_masked</span>
            <h2 id="users-table-heading">Maskeli kullanıcı listesi</h2>
          </div>
          <div class="toolbar-actions">
            <span class="count-pill">{{ users.length }} kullanıcı</span>
            <button type="button" class="ghost-button compact" :disabled="loading" @click="fetchUsers">
              {{ loading ? 'Yükleniyor…' : '↻ Yenile' }}
            </button>
          </div>
        </div>

        <div v-if="users.length" class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>KULLANICI</th>
                <th>ROL</th>
                <th>MASKELİ E-POSTA</th>
                <th>KAYNAK VIEW</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="user in users" :key="user.id">
                <td>
                  <span class="drone-icon">◉</span>
                  <span class="drone-name">
                    {{ user.display_name }}
                    <small>Kullanıcı #{{ user.id }}</small>
                  </span>
                </td>
                <td>
                  <span class="status" :class="user.role === 'admin' ? 'planned' : user.role === 'operator' ? 'active' : 'idle'">
                    {{ roleText[user.role] || user.role }}
                  </span>
                </td>
                <td><code>{{ user.email_masked }}</code></td>
                <td><span class="count-pill">v_users_masked</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="empty-state">
          {{ loading ? 'Kullanıcılar yükleniyor…' : 'Kayıtlı kullanıcı bulunamadı.' }}
        </p>
      </section>

      <section class="info-banner">
        <strong>Veri maskeleme notu:</strong>
        E-posta adresleri PostgreSQL tarafında <code>v_users_masked</code> görünümü ile maskelenir
        (<code>a***@example.test</code>); ham e-posta verisi API yanıtlarında yer almaz.
      </section>
    </template>
  </div>
</template>
