const fields = [
  'temperature_2m', 'relative_humidity_2m', 'precipitation',
  'weather_code', 'wind_speed_10m', 'wind_direction_10m'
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
const url = new URL('https://api.open-meteo.com/v1/forecast');
url.search = new URLSearchParams({
  latitude: '38.612',
  longitude: '27.426',
  current: fields.join(','),
  temperature_unit: 'celsius',
  wind_speed_unit: 'kmh',
  precipitation_unit: 'mm',
  timezone: 'UTC',
  timeformat: 'unixtime',
  forecast_days: '1'
});

function createWeatherService(fetchWeather = fetch) {
  let cached;
  let expiresAt = 0;
  let pending;

  async function fetchCurrent() {
    const response = await fetchWeather(url, { signal: AbortSignal.timeout(4500) });
    if (!response.ok) throw new Error('Open-Meteo request failed');
    const { current } = await response.json();
    if (!current || !Number.isSafeInteger(current.time) ||
        !fields.every(field => Number.isFinite(current[field]))) {
      throw new Error('Incomplete Open-Meteo response');
    }

    const direction = ((current.wind_direction_10m % 360) + 360) % 360;
    cached = {
      location: 'Manisa',
      observedAt: new Date(current.time * 1000).toISOString(),
      temperatureC: current.temperature_2m,
      windSpeedKmh: current.wind_speed_10m,
      windDirection: directions[Math.round(direction / 45) % directions.length],
      precipitationMm: current.precipitation,
      humidityPercent: current.relative_humidity_2m,
      condition: conditions.get(current.weather_code) ?? 'Bilinmiyor'
    };
    expiresAt = Date.now() + 5 * 60 * 1000;
    return cached;
  }

  return async function currentWeather() {
    if (Date.now() < expiresAt) return cached;
    pending ??= fetchCurrent().finally(() => { pending = undefined; });
    return pending;
  };
}

module.exports = { createWeatherService };
