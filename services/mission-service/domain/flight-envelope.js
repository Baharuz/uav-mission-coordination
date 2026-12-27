// Altitudes refer to Open-Meteo model levels above ground, in metres.
const profiles = {
  quad: { name: 'Quadcopter', wind: [25, 35], rain: [0.5, 2] },
  wing: { name: 'Fixed Wing', wind: [35, 50], rain: [1, 4] }
};
const rank = { go: 0, caution: 1, no_go: 2 };

function windLevel(altitude) {
  return [10, 80, 120].reduce((nearest, height) =>
    Math.abs(height - altitude) <= Math.abs(nearest - altitude) ? height : nearest);
}

function evaluateDrone(drone, weather) {
  const model = drone.model.trim().toLowerCase().replace(/[-_ ]+/g, ' ');
  const wing = ['fixed wing', 'fixedwing', 'sabit kanat'].includes(model);
  const profile = wing ? profiles.wing : profiles.quad;
  const recognized = wing || ['quadcopter', 'quadrotor', 'multirotor', 'quad'].includes(model);
  return {
    droneId: Number(drone.drone_id), serialNumber: drone.serial_number, model: drone.model,
    batteryPercent: drone.battery_percent,
    ...evaluateConditions(profile, weather, drone.battery_percent, recognized)
  };
}

// The general outlook has no assigned vehicle or battery. A mission supplies both.
function evaluateConditions(profile, weather, batteryPercent, recognized = true) {
  const result = { profile: profile.name, decision: 'go', reasons: [] };
  function add(level, reason) {
    if (rank[level] > rank[result.decision]) result.decision = level;
    result.reasons.push(reason);
  }
  if (!weather) {
    add('caution', 'Hava verisine ulaşılamıyor. Kalkış öncesinde hava koşullarını yerinde kontrol edin.');
    return result;
  }
  if (!recognized) {
    add('caution', 'Model tanınmadı. Quadcopter sınırları kullanıldı.');
  }
  const { windSpeedKmh: wind, windHeightM, precipitationMm: rain, weatherCode: code } = weather;
  const [windWarning, windLimit] = profile.wind;
  const [rainWarning, rainLimit] = profile.rain;
  if (wind > windLimit) {
    add('no_go', `${windHeightM} m seviyesinde ${wind} km/sa rüzgâr (${profile.name} limiti: ${windLimit} km/sa).`);
  } else if (wind > windWarning) {
    add('caution', `${windHeightM} m seviyesinde ${wind} km/sa rüzgâr, ${windWarning} km/sa dikkat eşiğini aşıyor.`);
    if (batteryPercent != null && batteryPercent < 40) {
      add('no_go', `Pil %${batteryPercent}. Bu rüzgârda dönüş için en az %40 pil gerekiyor.`);
    }
  }
  if (rain > rainLimit) {
    add('no_go', `${rain} mm yağış, ${profile.name} için ${rainLimit} mm sınırını aşıyor.`);
  } else if (rain > rainWarning) {
    add('caution', `${rain} mm yağış, ${rainWarning} mm dikkat eşiğini aşıyor.`);
  }
  if (code >= 95 && code <= 99) add('no_go', 'Gök gürültülü fırtına riski var.');
  if ([56, 57, 66, 67].includes(code)) {
    add('no_go', 'Donan çisenti veya donan yağmur nedeniyle pervanelerde buzlanma riski var.');
  }
  if (code === 85 || code === 86) add('no_go', 'Kar sağanağı uçuşu engelliyor.');
  if (code >= 71 && code <= 77) add('no_go', 'Kar yağışı uçuşu engelliyor.');
  if (code >= 45 && code <= 48) add('caution', 'Sis nedeniyle görüş mesafesi kısıtlı.');
  if (!result.reasons.length) add('go', 'Rüzgâr ve yağış araç sınırları içinde, hava kodu uygun.');
  return result;
}

function weatherOutlook(weather) {
  return [10, 80, 120].map(windHeightM => {
    const windSpeedKmh = weather.windSpeedsKmh[windHeightM];
    const level = { ...weather, windHeightM, windSpeedKmh };
    return { windHeightM, windSpeedKmh,
      quadcopter: evaluateConditions(profiles.quad, level),
      fixedWing: evaluateConditions(profiles.wing, level) };
  });
}

function evaluateFleet(missionId, point, drones, weather) {
  const vehicles = drones.map(drone => evaluateDrone(drone, weather));
  const decision = vehicles.reduce((current, vehicle) =>
    rank[vehicle.decision] > rank[current] ? vehicle.decision : current, weather ? 'go' : 'caution');
  return { missionId, point, weather, weatherStatus: weather ? 'available' : 'weather_unavailable',
    decision, vehicles };
}

module.exports = { weatherOutlook, windLevel, evaluateDrone, evaluateFleet };
