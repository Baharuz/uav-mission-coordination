const domain = require('./domain/mission');
const { evaluateFleet, windLevel, weatherOutlook } = require('./domain/flight-envelope');
const { createWeatherService, MANISA } = require('../weather-service/current-weather');
const { makeGrid } = require('./domain/sitl-grid');

class MissionService {
  constructor(repository, currentWeather = createWeatherService()) {
    this.currentWeather = currentWeather;
    this.repository = repository;
  }

  async create(body) {
    const input = domain.newMission(body);
    const waypoints = domain.missionWaypoints(body?.waypoints);
    try {
      return await this.repository.transaction(async repo => {
        const mission = await repo.create(input);
        await repo.insertWaypoints(mission.id, waypoints);
        return { ...mission, ...await repo.summary(mission.id) };
      });
    } catch (error) {
      if (error.code === '23503') throw new domain.MissionError(400, 'Creator does not exist');
      throw error;
    }
  }

  list() {
    return this.repository.list();
  }

  async assign(missionId, body) {
    const id = domain.id(missionId, 'mission ID');
    const droneId = domain.id(body?.droneId, 'drone ID');
    const operatorId = domain.id(body?.operatorId, 'operator ID');
    return this.repository.transaction(async repo => {
      const mission = await repo.lock(id);
      if (!mission) throw new domain.MissionError(404, 'Mission not found');
      domain.assertAssignable(mission.status);
      try {
        await repo.assign(id, droneId, operatorId);
      } catch (error) {
        if (error.code === 'P0001' || error.code === '23505') {
          throw new domain.MissionError(409, 'Mission assignment failed');
        }
        throw error;
      }
    });
  }

  async weatherOverview({ lat, lon } = {}) {
    let point = MANISA;
    const hasLat = lat !== undefined && String(lat).trim() !== '';
    const hasLon = lon !== undefined && String(lon).trim() !== '';
    if (hasLat !== hasLon) {
      throw new domain.MissionError(400, 'Enlem ve boylam birlikte verilmelidir.');
    }
    if (hasLat) {
      const latitude = Number(lat);
      const longitude = Number(lon);
      if (!Number.isFinite(latitude) || latitude < -90 || latitude > 90 ||
          !Number.isFinite(longitude) || longitude < -180 || longitude > 180) {
        throw new domain.MissionError(400, 'Geçerli enlem (-90..90) ve boylam (-180..180) değerleri girin.');
      }
      point = { latitude: Number(latitude.toFixed(4)), longitude: Number(longitude.toFixed(4)) };
    }
    let weather;
    try {
      weather = await this.currentWeather(point);
    } catch {
      throw new domain.MissionError(503, 'Hava durumu verisine şu anda ulaşılamıyor.');
    }
    return { ...weather, coordinates: point, flightOutlook: weatherOutlook(weather) };
  }

  async flightWeather(id) {
    const waypoint = await this.repository.firstWaypoint(id);
    const point = waypoint ? { ...waypoint, source: 'waypoint' }
      : { ...MANISA, targetAltitudeM: 10, source: 'manisa' };
    const windHeightM = windLevel(point.targetAltitudeM);
    try {
      const data = await this.currentWeather(point);
      const windSpeedKmh = data.windSpeedsKmh[windHeightM];
      return { point, weather: { ...data, windHeightM, windSpeedKmh } };
    } catch {
      return { point, weather: null };
    }
  }

  async preflight(missionId) {
    const id = domain.id(missionId, 'mission ID');
    if (!await this.repository.find(id)) throw new domain.MissionError(404, 'Mission not found');
    const [{ point, weather }, drones] = await Promise.all([
      this.flightWeather(id), this.repository.assignments(id)
    ]);
    return evaluateFleet(id, point, drones, weather);
  }

  async changeStatus(missionId, status, { overrideWeather = false, role } = {}) {
    const id = domain.id(missionId, 'mission ID');
    const target = domain.targetStatus(status);
    if (typeof overrideWeather !== 'boolean' || (overrideWeather && target !== 'active')) {
      throw new domain.MissionError(400, 'Invalid overrideWeather option');
    }
    if (overrideWeather && !['operator', 'admin'].includes(role)) {
      throw new domain.MissionError(403, 'Hava kontrolünü yalnızca operatör veya yönetici geçersiz kılabilir.');
    }

    // Do not hold PostgreSQL locks while contacting Open-Meteo.
    let forecast;
    if (target === 'active') {
      const mission = await this.repository.find(id);
      if (!mission) throw new domain.MissionError(404, 'Mission not found');
      domain.assertTransition(mission.status, target);
      forecast = await this.flightWeather(id);
    }
    const result = await this.repository.transaction(async repo => {
      const mission = await repo.lock(id);
      if (!mission) throw new domain.MissionError(404, 'Mission not found');
      domain.assertTransition(mission.status, target);
      if (target === 'active') {
        const ids = await repo.lockAssignedDrones(id);
        if (!ids.length || !(await repo.allDronesAvailable(ids))) {
          throw new domain.MissionError(409, 'Activation requires available assigned drones');
        }
        const waypoint = await repo.firstWaypoint(id);
        const { point, weather } = forecast;
        if (Boolean(waypoint) !== (point.source === 'waypoint') ||
            (waypoint && (waypoint.latitude !== point.latitude || waypoint.longitude !== point.longitude ||
              waypoint.targetAltitudeM !== point.targetAltitudeM))) {
          throw new domain.MissionError(409, 'Görev noktası değişti. Uçuş öncesi kontrolü tekrarlayın.');
        }
        const check = evaluateFleet(id, point, await repo.assignments(id), weather);
        const blocked = check.vehicles.filter(vehicle => vehicle.decision === 'no_go');
        for (const drone of blocked) {
          const message = overrideWeather
            ? `Hava durumu engeli yetkili kullanıcı tarafından aşıldı (${role})`
            : 'Hava durumu nedeniyle uçuş engellendi';
          await repo.weatherAlert(id, drone.droneId, overrideWeather ? 'warning' : 'critical',
            `${message}: ${drone.reasons.join(' ')}`);
        }
        // Commit the alerts before returning the conflict to the caller.
        if (blocked.length && !overrideWeather) return { blocked: check };
        await repo.start(id);
        await repo.setDroneStatus(ids, 'active');
        return { ...await repo.find(id), preflight: check, weatherOverridden: blocked.length > 0 };
      } else if (target === 'completed') {
        await repo.complete(id);
      } else {
        if (mission.status === 'active') {
          const ids = await repo.lockAssignedDrones(id);
          await repo.setDroneStatus(ids, 'idle');
        }
        await repo.cancel(id);
      }
      return repo.find(id);
    });
    if (result.blocked) {
      const error = new domain.MissionError(409, 'Hava durumu nedeniyle uçuş engellendi.');
      error.preflight = result.blocked;
      throw error;
    }
    return result;
  }

  async planSitl(missionId, area) {
    const id = domain.id(missionId, 'mission ID');
    return this.repository.transaction(async repo => {
      const mission = await repo.lock(id);
      if (!mission) throw new domain.MissionError(404, 'Mission not found');
      if (mission.status !== 'active') throw new domain.MissionError(409, 'SITL mission must be active');
      if ((await repo.sitlGrid(id)).runs.length) throw new domain.MissionError(409, 'SITL grid already exists');
      await repo.saveSitlGrid(id, makeGrid(area ?? {}, await repo.sitlFleet(id)));
      return repo.sitlGrid(id);
    });
  }

  async sitlProgress(missionId) {
    const id = domain.id(missionId, 'mission ID');
    if (!await this.repository.find(id)) throw new domain.MissionError(404, 'Mission not found');
    return this.repository.sitlGrid(id);
  }

  async details(missionId) {
    const id = domain.id(missionId, 'mission ID');
    const [mission, assignments, waypoints, items] = await Promise.all([
      this.repository.summary(id), this.repository.assignments(id),
      this.repository.waypoints(id), this.repository.recentHistory(id)
    ]);
    if (!mission) throw new domain.MissionError(404, 'Mission not found');
    return { mission, assignments, waypoints, history: { available: true, items } };
  }

  async recentHistory() {
    return { available: true, items: await this.repository.recentHistory() };
  }

  async history(missionId) {
    const id = domain.id(missionId, 'mission ID');
    if (!(await this.repository.find(id))) throw new domain.MissionError(404, 'Mission not found');
    return this.repository.history(id);
  }
}

module.exports = MissionService;
