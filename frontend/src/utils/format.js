export const statusText = {
  active: 'Aktif',
  idle: 'Hazır',
  maintenance: 'Bakımda',
  disconnected: 'Bağlantı kesildi',
  planned: 'Planlandı',
  completed: 'Tamamlandı',
  cancelled: 'İptal'
}

export const severityText = {
  critical: 'Kritik',
  warning: 'Uyarı',
  info: 'Bilgi'
}

export const roleText = {
  admin: 'Yönetici',
  operator: 'Operatör',
  viewer: 'İzleyici'
}

export const roleDescription = {
  admin: 'Yönetici (tam yetki)',
  operator: 'Operatör (görev & atama)',
  viewer: 'İzleyici (salt okunur)'
}

export const healthStatusText = {
  online: 'Çevrimiçi',
  degraded: 'Kısmi / Beklemede',
  offline: 'Çevrimdışı'
}

export function fleetStatus(drone) {
  if (!drone) return 'idle'
  return drone.connected === false ? 'disconnected' : drone.status
}

export function formatTime(value, precise = false) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('tr-TR', {
    dateStyle: 'short',
    timeStyle: precise ? 'medium' : 'short'
  }).format(date)
}

export function formatClock(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('tr-TR', {
    hour: '2-digit',
    minute: '2-digit'
  }).format(date)
}

export function formatCoord(lat, lon, digits = 5) {
  if (lat == null || lon == null) return '—'
  const latNum = Number(lat)
  const lonNum = Number(lon)
  if (!Number.isFinite(latNum) || !Number.isFinite(lonNum)) return '—'
  return `${latNum.toFixed(digits)}, ${lonNum.toFixed(digits)}`
}

export function formatAltitude(value) {
  if (value == null) return '—'
  return `${Number(value).toFixed(1)} m`
}

export function haversineKm(lat1, lon1, lat2, lon2) {
  const nums = [lat1, lon1, lat2, lon2].map(Number)
  if (!nums.every(Number.isFinite)) return null
  const [a1, o1, a2, o2] = nums
  const toRad = (deg) => (deg * Math.PI) / 180
  const dLat = toRad(a2 - a1)
  const dLon = toRad(o2 - o1)
  const sinLat = Math.sin(dLat / 2)
  const sinLon = Math.sin(dLon / 2)
  const h = sinLat * sinLat + Math.cos(toRad(a1)) * Math.cos(toRad(a2)) * sinLon * sinLon
  return 6371 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h))
}

export function formatElapsedSince(value, nowMs = Date.now()) {
  if (!value) return ''
  const ts = Date.parse(value)
  if (!Number.isFinite(ts)) return ''
  const diffMs = Math.max(0, nowMs - ts)
  const days = Math.floor(diffMs / 86400000)
  if (days >= 1) return `${days} gündür`
  const hours = Math.floor(diffMs / 3600000)
  if (hours >= 1) return `${hours} saattir`
  const mins = Math.floor(diffMs / 60000)
  if (mins >= 1) return `${mins} dakikadır`
  return 'az önce'
}
