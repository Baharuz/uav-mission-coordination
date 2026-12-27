// Only preload in isolated test processes. Gateway authorization and PostgreSQL stay live.
const realFetch = global.fetch;
global.fetch = async function (input, options) {
  const url = new URL(input);
  if (url.hostname !== 'api.open-meteo.com') return realFetch(input, options);
  if (url.searchParams.get('latitude') === '41.12') throw new Error('simulated outage');
  const current = { time: 1798186500, temperature_2m: 18, relative_humidity_2m: 68,
    wind_direction_10m: 315, wind_speed_10m: 12, wind_speed_80m: 30, wind_speed_120m: 42,
    precipitation: 0, weather_code: 2 };
  return Response.json({current});
};
