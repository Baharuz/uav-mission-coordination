const fields = [
  'temperature_2m', 'relative_humidity_2m', 'precipitation',
  'weather_code', 'wind_speed_10m', 'wind_direction_10m', 'wind_speed_80m', 'wind_speed_120m'
];
const directions = [
  'Kuzey', 'Kuzeydoğu', 'Doğu', 'Güneydoğu',
  'Güney', 'Güneybatı', 'Batı', 'Kuzeybatı'
];
const conditions = new Map([
  [0, 'Açık'], [1, 'Az bulutlu'], [2, 'Parçalı bulutlu'], [3, 'Kapalı'],
  [45, 'Sisli'], [48, 'Kırağılı sis'],
  [51, 'Hafif çisenti'], [53, 'Çisenti'], [55, 'Yoğun çisenti'],
  [56, 'Hafif donan çisenti'], [57, 'Yoğun donan çisenti'],
  [61, 'Hafif yağmur'], [63, 'Yağmur'], [65, 'Kuvvetli yağmur'],
  [66, 'Hafif donan yağmur'], [67, 'Kuvvetli donan yağmur'],
  [71, 'Hafif kar'], [73, 'Kar yağışı'], [75, 'Yoğun kar'], [77, 'Kar taneleri'],
  [80, 'Hafif sağanak'], [81, 'Sağanak'], [82, 'Kuvvetli sağanak'],
  [85, 'Hafif kar sağanağı'], [86, 'Yoğun kar sağanağı'],
  [95, 'Gök gürültülü fırtına'], [96, 'Hafif dolulu fırtına'], [99, 'Kuvvetli dolulu fırtına']
]);
const MANISA = Object.freeze({ latitude: 38.612, longitude: 27.426 });
const TTL_MS = 5 * 60 * 1000;
const MAX_COORDINATES = 256;

async function fetchCurrent({ latitude, longitude }, fetchWeather, timeoutMs) {
  const url = new URL('https://api.open-meteo.com/v1/forecast');
  url.search = new URLSearchParams({
    latitude, longitude, current: fields.join(','), temperature_unit: 'celsius',
    wind_speed_unit: 'kmh', precipitation_unit: 'mm', timezone: 'UTC',
    timeformat: 'unixtime', forecast_days: '1'
  });
  const response = await fetchWeather(url, { signal: AbortSignal.timeout(timeoutMs) });
  if (!response.ok) throw new Error('Open-Meteo request failed');
  const { current } = await response.json();
  if (!current || !Number.isSafeInteger(current.time) ||
      !fields.every(field => Number.isFinite(current[field])) ||
      !Number.isInteger(current.weather_code) || current.precipitation < 0 ||
      [10, 80, 120].some(height => current['wind_speed_' + height + 'm'] < 0)) {
    throw new Error('Incomplete Open-Meteo response');
  }
  const direction = ((current.wind_direction_10m % 360) + 360) % 360;
  return {
    location: latitude === MANISA.latitude && longitude === MANISA.longitude ? 'Manisa' : 'Görev noktası',
    observedAt: new Date(current.time * 1000).toISOString(),
    temperatureC: current.temperature_2m,
    windSpeedKmh: current.wind_speed_10m,
    windSpeedsKmh: { 10: current.wind_speed_10m, 80: current.wind_speed_80m, 120: current.wind_speed_120m },
    windDirection: directions[Math.round(direction / 45) % directions.length],
    precipitationMm: current.precipitation,
    humidityPercent: current.relative_humidity_2m,
    weatherCode: current.weather_code,
    condition: conditions.get(current.weather_code) ?? 'Bilinmiyor'
  };
}


// The SOA check must reflect the upstream response even when a forecast is cached.
async function probeOpenMeteo(timeoutMs) {
  await fetchCurrent(MANISA, fetch, timeoutMs);
  return true;
}

function createWeatherService(fetchWeather = fetch) {
  const cache = new Map();

  return async function currentWeather({ latitude, longitude } = MANISA) {
    const key = [latitude, longitude].join(',');
    const existing = cache.get(key);
    if (existing && existing.expiresAt > Date.now()) return existing.promise;
    if (cache.size >= MAX_COORDINATES) cache.delete(cache.keys().next().value);
    const entry = { expiresAt: Date.now() + TTL_MS };
    entry.promise = fetchCurrent({ latitude, longitude }, fetchWeather, 4000).catch(error => {
      if (cache.get(key) === entry) cache.delete(key);
      throw error;
    });
    cache.set(key, entry);
    return entry.promise;
  };
}

module.exports = { createWeatherService, MANISA, probeOpenMeteo };
