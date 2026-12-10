const domain = require('./domain/mission');
const { makeGrid } = require('./domain/sitl-grid');

class MissionService {
  constructor(repository) {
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

  async changeStatus(missionId, status) {
    const id = domain.id(missionId, 'mission ID');
    const target = domain.targetStatus(status);
    return this.repository.transaction(async repo => {
      const mission = await repo.lock(id);
      if (!mission) throw new domain.MissionError(404, 'Mission not found');
      domain.assertTransition(mission.status, target);
      if (target === 'active') {
        const ids = await repo.lockAssignedDrones(id);
        if (!ids.length || !(await repo.allDronesAvailable(ids))) {
          throw new domain.MissionError(409, 'Activation requires available assigned drones');
        }
        await repo.start(id);
        await repo.setDroneStatus(ids, 'active');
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
