
<script setup>
import { ref, onMounted } from 'vue'
import axios from 'axios'

const drones = ref([])
const missions = ref([])
const alerts = ref([])
const error = ref('')
const api = import.meta.env.VITE_API_URL || 'http://localhost:3000'

onMounted(async () => {
  try {
    const [fleet, missionList, alertList] = await Promise.all([
      axios.get(`${api}/api/fleet`),
      axios.get(`${api}/api/missions`),
      axios.get(`${api}/api/alerts`)
    ])
    drones.value = fleet.data
    missions.value = missionList.data
    alerts.value = alertList.data
  } catch {
    error.value = 'Veritabanı verileri yüklenemedi'
  }
})
</script>

<template>
  <main class="dashboard">
    <h1>İHA Görev Koordinasyonu</h1>
    <p>Filo ve görev kontrol paneli</p>

    <p v-if="error">{{ error }}</p>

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
</style>
