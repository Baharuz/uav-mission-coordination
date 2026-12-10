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

export function formatCoord(lat, lon) {
  if (lat == null || lon == null) return '—'
  return `${Number(lat).toFixed(5)}, ${Number(lon).toFixed(5)}`
}

export function formatAltitude(value) {
  if (value == null) return '—'
  return `${Number(value).toFixed(1)} m`
}
