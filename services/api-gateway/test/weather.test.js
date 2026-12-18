const test = require("node:test");
const assert = require("node:assert/strict");
const { getWeather } = require("../weather");

const valid = {
  latitude: 39.93, longitude: 32.86,
  current: { temperature_2m: 18, relative_humidity_2m: 55, wind_speed_10m: 12, weather_code: 1 },
  current_units: { temperature_2m: "°C", relative_humidity_2m: "%", wind_speed_10m: "km/h", weather_code: "wmo code" }
};

test("returns current Open-Meteo weather with requested coordinates", async () => {
  const result = await getWeather({ latitude: "41", longitude: "29" }, async url => {
    assert.equal(url.searchParams.get("latitude"), "41");
    assert.equal(url.searchParams.get("longitude"), "29");
    return { ok: true, json: async () => valid };
  });
  assert.equal(result.source, "Open-Meteo");
  assert.equal(result.current.temperature_2m, 18);
});

test("rejects invalid coordinates before contacting provider", async () => {
  await assert.rejects(getWeather({ latitude: "91" }, () => { throw new Error("should not call"); }), RangeError);
  await assert.rejects(getWeather({ longitude: "" }, () => { throw new Error("should not call"); }), RangeError);
});

test("propagates provider HTTP and connection failures", async () => {
  await assert.rejects(getWeather({}, async () => ({ ok: false, status: 502 })), /HTTP 502/);
  await assert.rejects(getWeather({}, async () => { throw new Error("offline"); }), /offline/);
});

test("rejects incomplete provider responses", async () => {
  await assert.rejects(getWeather({}, async () => ({ ok: true, json: async () => ({ current: {} }) })), /missing current weather/);
});
