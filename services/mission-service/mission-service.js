const domain = require('./domain/mission');

class MissionService {
  constructor(repository) {
    this.repository = repository;
  }

  async create(body) {
    const input = domain.newMission(body);
    try {
      return await this.repository.create(input);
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

  async history(missionId) {
    const id = domain.id(missionId, 'mission ID');
    if (!(await this.repository.find(id))) throw new domain.MissionError(404, 'Mission not found');
    return this.repository.history(id);
  }
}

module.exports = MissionService;
