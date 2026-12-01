
<script setup>
import { ref } from 'vue'
import axios from 'axios'

const drones = ref([])
const missions = ref([])
const alerts = ref([])
const error = ref('')
const apiKey = ref('')
const loaded = ref(false)
const api = import.meta.env.VITE_API_URL || 'http://localhost:3000'

async function loadDashboard() {
  error.value = ''
  loaded.value = false
  try {
    const config = { headers: { 'x-api-key': apiKey.value } }
    const [fleet, missionList, alertList] = await Promise.all([
      axios.get(`${api}/api/fleet`, config),
      axios.get(`${api}/api/missions`, config),
      axios.get(`${api}/api/alerts`, config)
    ])
    drones.value = fleet.data
    missions.value = missionList.data
    alerts.value = alertList.data
    loaded.value = true
  } catch {
    error.value = 'Erişim reddedildi veya veritabanı verileri yüklenemedi'
  }
}
</script>

<template>
  <main class="dashboard">
    <h1>İHA Görev Koordinasyonu</h1>
    <p>Filo ve görev kontrol paneli</p>

    <form class="access" @submit.prevent="loadDashboard">
      <label for="api-key">API erişim anahtarı</label>
      <input id="api-key" v-model="apiKey" type="password" autocomplete="off" required>
      <button type="submit">Paneli aç</button>
    </form>

    <p v-if="error">{{ error }}</p>

    <template v-if="loaded">
    <h2>Filo</h2>
    <section class="fleet">
      <article v-for="drone in drones" :key="drone.id" class="card">
        <h2>{{ drone.name }}</h2>
        <p>Model: {{ drone.model }}</p>
        <p>Batarya: {{ drone.battery_percent }}%</p>
        <p>Durum: {{ drone.status }}</p>
        <p>Son irtifa: {{ drone.altitude_m ?? '—' }} m</p>
      </article>
    </section>
    <h2>Görevler</h2>
    <section class="fleet">
      <article v-for="mission in missions" :key="mission.id" class="card">
        <h3>{{ mission.name }}</h3>
        <p>Durum: {{ mission.status }}</p>
        <p>{{ mission.drone_count }} İHA · {{ mission.waypoint_count }} rota noktası</p>
      </article>
    </section>
    <h2>Açık uyarılar</h2>
    <section class="fleet">
      <article v-for="alert in alerts" :key="alert.id" class="card">
        <h3>{{ alert.drone_name }}</h3>
        <p>{{ alert.severity }}: {{ alert.message }}</p>
      </article>
    </section>
    </template>
  </main>
</template>

<style scoped>
.dashboard {
  min-height: 100vh;
  padding: 40px;
  background: #0f172a;
  color: white;
  font-family: Arial, sans-serif;
}

.fleet {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  margin-top: 30px;
}

.card {
  background: #1e293b;
  padding: 24px;
  border-radius: 12px;
  min-width: 220px;
}
.access { display:flex; flex-wrap:wrap; align-items:center; gap:12px; margin:24px 0 }
.access input { padding:10px; border-radius:6px; border:1px solid #94a3b8; background:#fff; color:#0f172a }
.access button { padding:11px 16px; border:0; border-radius:6px; background:#67e8f9; color:#0f172a; cursor:pointer }
</style>
