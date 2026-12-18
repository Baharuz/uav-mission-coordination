const REQUIRED = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m", "weather_code"];

function parseCoordinate(value, fallback, min, max) {
  if (value === undefined) return fallback;
  if (typeof value !== "string" || !value.trim()) throw new RangeError("Invalid coordinates");
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed < min || parsed > max) throw new RangeError("Invalid coordinates");
  return parsed;
}

async function getWeather(query, fetchImpl = fetch) {
  const latitude = parseCoordinate(query.latitude, 39.93, -90, 90);
  const longitude = parseCoordinate(query.longitude, 32.86, -180, 180);
  const url = new URL("https://api.open-meteo.com/v1/forecast");
  url.searchParams.set("latitude", String(latitude));
  url.searchParams.set("longitude", String(longitude));
  url.searchParams.set("current", REQUIRED.join(","));
  url.searchParams.set("timezone", "auto");
  const response = await fetchImpl(url, { signal: AbortSignal.timeout(5000) });
  if (!response.ok) throw new Error(`Open-Meteo HTTP ${response.status}`);
  const data = await response.json();
  if (!data || !data.current || !data.current_units ||
      REQUIRED.some(key => !Number.isFinite(data.current[key]) || typeof data.current_units[key] !== "string")) {
    throw new Error("Open-Meteo response missing current weather");
  }
  return { source: "Open-Meteo", latitude: data.latitude, longitude: data.longitude, current: data.current, current_units: data.current_units };
}

module.exports = { getWeather };
