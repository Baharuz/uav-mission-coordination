"""Run the experiment manifest against isolated PX4/Gazebo instances.

Coordinates, wind and odometry are injected into Gazebo/PX4; battery policy
uses the manifest's explicit simulated consumption model. Raw PX4 battery is
recorded independently. This runner never writes to a production database.
"""
import argparse
from collections import deque
import csv
from datetime import datetime, timezone
import fcntl
import heapq
import json
import math
import os
from pathlib import Path
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

from audit_outputs import audit, effective_settings, read_manifest
from verify_reset_resume import INSTANCES, publish, spawn, stop, verify
from gz.transport13 import Node
from gz.msgs10.clock_pb2 import Clock
from gz.msgs10.pose_v_pb2 import Pose_V
from gz.msgs10.wind_pb2 import Wind

ROOT = Path(__file__).resolve().parent
DEADLINE_S = 240
CRUISE_M = (6, 8, 10)
CELL_RADIUS_M = 1.0
TRUTH_CELL_RADIUS_M = 1.5
CELL_SCAN_S = 18.0
SPEED_MPS = 2.0
RESERVE_PP = 5.0
UNCERTAINTY_WEIGHT = 10.0
MAX_UNCERTAINTY_M = 0.5


def stamp():
    return datetime.now(timezone.utc).isoformat()


def sim_seconds(value):
    return value.sec + value.nsec * 1e-9


class Scene:
    def __init__(self, models):
        self.node = Node()
        self.clock = None
        self.poses = {model: deque(maxlen=600) for model in models}
        self.wind_observed = None
        self.node.subscribe(Clock, '/world/default/clock', self.on_clock)
        self.node.subscribe(Pose_V, '/world/default/pose/info', self.on_pose)
        self.node.subscribe(Wind, '/world/default/wind_info', self.on_wind)
        self.wind_publisher = self.node.advertise('/world/default/wind', Wind)

    def on_clock(self, message):
        self.clock = sim_seconds(message.sim)

    def on_pose(self, message):
        current = sim_seconds(message.header.stamp) if message.HasField('header') else self.clock
        if current is None:
            return
        for pose in message.pose:
            if pose.name in self.poses:
                self.poses[pose.name].append((current, (pose.position.y, pose.position.x, -pose.position.z)))

    def on_wind(self, message):
        self.wind_observed = message.linear_velocity.x

    def pose(self, model, delay=0):
        values = self.poses[model].copy()
        if not values or self.clock is None or self.clock - values[-1][0] > 0.5:
            return None
        cutoff = self.clock - delay
        return next((pos for time_s, pos in reversed(values) if time_s <= cutoff), None)

    def wind(self, speed):
        message = Wind(enable_wind=True)
        message.linear_velocity.x = speed
        if not self.wind_publisher.publish(message):
            raise RuntimeError('Gazebo wind message could not be published')


def build_world(package, directory, obstacles):
    tree = ET.parse(package / 'share/gz/worlds/default.sdf')
    world = tree.getroot().find('world')
    # An explicit SDF plugin suppresses Gazebo's fallback server plugin list.
    # Preserve every system used by the packaged PX4 world.
    for system in ET.parse(package / 'share/gz/server.config').getroot().findall('plugins/plugin'):
        system.attrib.pop('entity_name', None)
        system.attrib.pop('entity_type', None)
        world.append(system)
    ET.SubElement(ET.SubElement(world, 'wind'), 'linear_velocity').text = '0 0 0'
    plugin = ET.SubElement(world, 'plugin', filename='gz-sim-wind-effects-system', name='gz::sim::systems::WindEffects')
    ET.SubElement(plugin, 'force_approximation_scaling_factor').text = '1'
    for obstacle in obstacles:
        model = ET.SubElement(world, 'model', name=obstacle['id'])
        ET.SubElement(model, 'static').text = 'true'
        ET.SubElement(model, 'pose').text = f"{obstacle['east_m']} {obstacle['north_m']} {obstacle['height_m']/2} 0 0 0"
        link = ET.SubElement(model, 'link', name='structure')
        for kind in ('collision', 'visual'):
            element = ET.SubElement(link, kind, name=kind)
            box = ET.SubElement(ET.SubElement(element, 'geometry'), 'box')
            ET.SubElement(box, 'size').text = f"{obstacle['east_size_m']} {obstacle['north_size_m']} {obstacle['height_m']}"
    path = directory / 'default.sdf'
    tree.write(path, encoding='utf-8', xml_declaration=True)
    # Enable physical wind force on the PX4 model without editing its installed package.
    models = directory / 'models'
    models.mkdir()
    shutil.copytree(package / 'share/gz/models/x500_base', models / 'x500_base', symlinks=True)
    base = models / 'x500_base/model.sdf'
    model_tree = ET.parse(base)
    model = model_tree.getroot().find('model')
    ET.SubElement(model, 'enable_wind').text = 'true'
    for link in model.findall('link'):
        if link.get('name') == 'base_link':
            ET.SubElement(link, 'enable_wind').text = 'true'
    model_tree.write(base, encoding='utf-8', xml_declaration=True)
    return path, models


def clear(point, obstacles):
    return all(abs(point[0] - o['north_m']) > o['north_size_m']/2 + 1
               or abs(point[1] - o['east_m']) > o['east_size_m']/2 + 1 for o in obstacles)


def route(start, finish, obstacles):
    """Find a deterministic 1 m grid path with a 1 m obstacle clearance."""
    start_node, goal = tuple(round(x) for x in start), tuple(round(x) for x in finish)
    if not clear(start_node, obstacles) or not clear(goal, obstacles):
        return None
    if not obstacles:
        return [tuple(finish)]
    queue = [(math.dist(start_node, goal), 0, start_node)]
    costs, previous = {start_node: 0}, {}
    while queue:
        _, cost, node = heapq.heappop(queue)
        if cost != costs[node]:
            continue
        if node == goal:
            path = [goal]
            while path[-1] != start_node:
                path.append(previous[path[-1]])
            path.reverse()
            # Keep corners, avoiding stopping at every metre of a straight segment.
            corners = [path[i] for i in range(1, len(path)-1)
                       if (path[i][0]-path[i-1][0], path[i][1]-path[i-1][1]) !=
                       (path[i+1][0]-path[i][0], path[i+1][1]-path[i][1])]
            return corners + [tuple(finish)]
        for dn, de in ((1,0),(-1,0),(0,1),(0,-1)):
            next_node = (node[0]+dn, node[1]+de)
            if not all(-2 <= value <= 42 for value in next_node) or not clear(next_node, obstacles):
                continue
            if cost+1 < costs.get(next_node, math.inf):
                costs[next_node] = cost+1
                previous[next_node] = node
                heapq.heappush(queue, (cost+1+math.dist(next_node, goal), cost+1, next_node))
    return None


def path_length(start, path):
    return sum(math.dist(a, b) for a, b in zip([tuple(start)] + path, path))


def grid(design):
    area = design['survey_area']
    return [(r, c, area['north_min_m']+(r+0.5)*area['cell_size_m'],
             area['east_min_m']+(c+0.5)*area['cell_size_m'])
            for r in range(area['rows']) for c in (range(area['columns']) if r % 2 == 0 else range(area['columns']-1, -1, -1))]


class Flight:
    def __init__(self, link, launch, altitude, cells):
        self.v = link
        self.launch = tuple(launch[k] for k in ('launch_north_m','launch_east_m','launch_down_m'))
        self.altitude = altitude
        self.cells = deque(cells)
        self.path = deque()
        self.current = None
        self.mode = 'takeoff'
        self.origin = None
        self.truth_origin = None
        self.return_cause = None
        self.landing = None
        self.reason = None
        self.battery = float(launch['initial_battery_pct'])
        self.last_energy = 0.0
        self.connected = True
        self.uncertainty = None
        self.last_read = None
        self.error_sum = 0.0
        self.samples = 0
        self.actual_battery = None
        self.scan_started = None
        self.last_decision = -1.0

    def common(self):
        p = self.v.estimate()
        if p is None or self.origin is None:
            return None
        return tuple(p[i] - self.origin[i] + self.launch[i] for i in range(3))

    def aim(self, target):
        self.v.target = tuple(target[i] - self.launch[i] + self.origin[i] for i in range(3))

    def return_home(self, cause, obstacles, elapsed, records):
        if self.mode in ('return','land','finished'):
            return
        current = self.common()
        if not current:
            raise RuntimeError(f'{self.v.serial}: missing return position')
        path = route(current[:2], self.launch[:2], obstacles)
        self.return_cause = cause
        self.mode = 'return'
        self.current = None
        self.path = deque(path or [])
        records.append({'event':'return_started','vehicle':self.v.serial,'elapsed_s':elapsed,'reason':cause,'battery_pct':self.battery})
        if not path:
            self.reason = 'no_safe_return_path'
            self.mode = 'land'
            self.v.command(verify.MAV.MAV_CMD_NAV_LAND)
            self.v.target = None

    def outcome(self):
        if self.battery <= 0:
            classification = 'energy_depleted'
        elif self.landing is None or self.reason:
            classification = 'return_incomplete'
        else:
            classification = 'common_return' if self.return_cause == 'common' else 'early_return'
        return {'serial':self.v.serial,'classification':classification,'landed_at':self.landing if classification != 'return_incomplete' else None,
                'remaining_battery_pct':round(self.battery,4),'px4_battery_pct':self.actual_battery,
                'reason': self.reason or self.return_cause or 'return_not_confirmed',
                'rmse_m':math.sqrt(self.error_sum/self.samples) if self.samples else None,'samples':self.samples}


def launch_session(row, package, directory, design, events, records, measurements):
    obstacles = next(m['obstacles'] for m in design['maps'] if m['id']==row['map'])
    world_file, models = build_world(package, directory, obstacles)
    saved_partition = os.environ.get('GZ_PARTITION')
    partition = f'atlas-experiment-{directory.name}'
    os.environ['GZ_PARTITION'] = partition
    env = os.environ | {'GZ_SIM_RESOURCE_PATH':f'{models}:{package}/share/gz/models:{package}/share/gz/worlds',
        'GZ_SIM_SERVER_CONFIG_PATH':str(package/'share/gz/server.config'), 'GZ_SIM_SYSTEM_PLUGIN_PATH':str(package/'lib/gz/plugins'),
        'GZ_HOMEDIR':str(directory),'GZ_LOG_PATH':str(directory/'logs'),'GZ_FUEL_CACHE_PATH':str(directory/'fuel')}
    (directory/'logs').mkdir(); (directory/'fuel').mkdir()
    world = spawn(['gz','sim','-s','-r','--seed',row['seed'],str(world_file)],directory,env,directory/'gazebo.log')
    initial = json.loads(row['initial_state_json'])
    verify.SYSTEMS = tuple((v['system_id'],14540+i,f'x500_{i}') for v,i in zip(initial,INSTANCES))
    processes, flights, scene = [], [], None
    drain_seconds = 100/float(row['nominal_energy_pp_per_sim_second'])
    verify.PARAMETERS = verify.PARAMETERS | {'SIM_BAT_DRAIN':drain_seconds,'SIM_BAT_MIN_PCT':0.0,'COM_LOW_BAT_ACT':0}
    elapsed = 0
    try:
        # Allow the world transport partition to appear before starting PX4.
        scene = Scene([model for _,_,model in verify.SYSTEMS])
        until = time.monotonic()+45
        while scene.clock is None and time.monotonic()<until and world.poll() is None:
            time.sleep(.05)
        if scene.clock is None:
            raise RuntimeError('Gazebo clock unavailable')
        cells = grid(design)
        for index,(initial_vehicle,instance,settings) in enumerate(zip(initial,INSTANCES,verify.SYSTEMS)):
            vehicle = verify.Vehicle(*settings)
            flights.append(Flight(vehicle,initial_vehicle,CRUISE_M[index],cells[index::3]))
            local_dir = directory/f'vehicle-{instance}'; local_dir.mkdir()
            (local_dir/'etc').symlink_to(package/'etc',target_is_directory=True)
            setup = env | {'PX4_GZ_STANDALONE':'1','PX4_SYS_AUTOSTART':'4001','PX4_SIM_MODEL':'gz_x500','PX4_GZ_WORLD':'default',
                'PX4_GZ_MODEL_POSE':f"{initial_vehicle['launch_east_m']},{initial_vehicle['launch_north_m']},0,0,0,0",
                'PX4_PARAM_MAV_SYS_ID':str(initial_vehicle['system_id']),'PX4_PARAM_EKF2_GPS_CTRL':'0','PX4_PARAM_EKF2_EV_CTRL':'3',
                'PX4_PARAM_EKF2_HGT_REF':'3','PX4_PARAM_EKF2_EV_NOISE_MD':'0','PX4_PARAM_COM_RC_IN_MODE':'4',
                'PX4_PARAM_SIM_BAT_DRAIN':str(drain_seconds),'PX4_PARAM_SIM_BAT_MIN_PCT':'0',
                'PX4_PARAM_COM_LOW_BAT_ACT':'0','PX4_PARAM_MPC_XY_CRUISE':'3','PX4_PARAM_MPC_XY_VEL_MAX':'3'}
            processes.append(spawn([str(package/'bin/px4'),'-i',str(instance),'-d'],local_dir,setup,directory/f'px4-{instance}.log'))
        last_feed = -1.0
        last_heartbeat = -1.0
        last_clock_wall = time.monotonic()
        last_clock = scene.clock
        seed = int(row['seed'])
        last_wind = None
        def tick(run_elapsed=None):
            nonlocal last_feed,last_heartbeat,last_clock,last_clock_wall,last_wind
            if world.poll() is not None or any(p.poll() is not None for p in processes):
                raise RuntimeError('Gazebo or PX4 process exited')
            sim = scene.clock
            if sim != last_clock:
                last_clock,last_clock_wall = sim,time.monotonic()
            if time.monotonic()-last_clock_wall>5:
                raise RuntimeError('Gazebo simulation clock stalled')
            now = time.monotonic()
            if run_elapsed is not None:
                index = int(run_elapsed)
                if index != last_wind:
                    speed = float(row['mean_wind_east_mps'])+random.Random(f'{seed}:wind:{index}').gauss(0,float(row['gust_std_mps']))
                    scene.wind(speed); last_wind=index
                    records.append({'event':'wind','elapsed_s':run_elapsed,'requested_east_mps':speed,'previous_observed_east_mps':scene.wind_observed})
            for f in flights:
                v=f.v; v.read()
                if now-last_heartbeat>=.5:
                    v.heartbeat(); v.request()
                if now-last_feed>=.08 and 'HEARTBEAT' in v.messages:
                    delay=float(row['odometry_delay_ms'])/1000 if run_elapsed is not None else 0
                    pose=scene.pose(v.model,delay)
                    if pose:
                        if v.vision_origin is None:
                            v.vision_origin=pose[:2]
                        n,e,d=pose
                        n-=v.vision_origin[0]; e-=v.vision_origin[1]
                        if run_elapsed is not None:
                            rng=random.Random(f'{seed}:{v.system}:{int(run_elapsed*10)}')
                            sd=float(row['odometry_noise_std_per_horizontal_axis_m'])
                            n+=float(row['odometry_north_bias_m'])+rng.gauss(0,sd); e+=rng.gauss(0,sd)
                        v.vision((n,e,d),0,float(row['reported_odometry_std_per_axis_m']))
                # The local controller maintains its last safe setpoint during a
                # coordinator-link outage. The independent vision feed continues.
                v.setpoint()
            if now-last_feed>=.08: last_feed=now
            if now-last_heartbeat>=.5: last_heartbeat=now
            time.sleep(.01)
        def wait(check, timeout, label):
            until=time.monotonic()+timeout
            while time.monotonic()<until:
                tick()
                if check(): return
            raise RuntimeError(label)
        wait(lambda: all('HEARTBEAT' in f.v.messages and scene.pose(f.v.model) for f in flights),45,'Three local heartbeats/poses not available')
        for f in flights:
            f.v.command(verify.MAV.MAV_CMD_SET_MESSAGE_INTERVAL,verify.MAV.MAVLINK_MSG_ID_ESTIMATOR_STATUS,200000)
            f.v.command(verify.MAV.MAV_CMD_SET_MESSAGE_INTERVAL,verify.MAV.MAVLINK_MSG_ID_LOCAL_POSITION_NED,100000)
        wait(lambda: all(f.v.estimate() and all(k in f.v.params and math.isclose(f.v.params[k],v,rel_tol=1e-5,abs_tol=1e-5) for k,v in verify.PARAMETERS.items()) for f in flights),30,'EKF2 local position or required parameters unavailable')
        for f in flights:
            f.origin=f.v.estimate(); f.truth_origin=scene.pose(f.v.model)
            if math.dist(f.truth_origin,f.launch)>.25 or f.v.armed():
                raise RuntimeError(f'{f.v.serial} initial state does not match paired manifest')
            battery=f.v.messages.get('BATTERY_STATUS') or f.v.messages.get('SYS_STATUS')
            f.actual_battery=getattr(battery,'battery_remaining',None)
            if f.actual_battery is None or not 99<=f.actual_battery<=100:
                raise RuntimeError(f'{f.v.serial} initial PX4 battery not verified')
            f.aim(f.launch)
            records.append({'event':'initial','vehicle':f.v.serial,'position':f.truth_origin,'battery_pct':f.actual_battery,'params':f.v.params})
        until=time.monotonic()+2
        while time.monotonic()<until: tick()
        for f in flights: f.v.command(verify.MAV.MAV_CMD_DO_SET_MODE,1,6)
        wait(lambda: all(f.v.offboard() for f in flights),15,'Offboard unavailable')
        for f in flights: f.v.command(verify.MAV.MAV_CMD_COMPONENT_ARM_DISARM,1)
        wait(lambda: all(f.v.armed() for f in flights),15,'Arming unsuccessful')
        start=scene.clock; last_sample=-1; visited=set(); handed_off=set(); deadline_met=False
        for f in flights: f.aim((*f.launch[:2],-f.altitude))
        while elapsed<DEADLINE_S and any(f.mode!='finished' for f in flights):
            tick(scene.clock-start)
            elapsed=scene.clock-start
            for event in events:
                if event['status'] is None and elapsed>=event['scheduled_s']:
                    if elapsed-event['scheduled_s']>.05: raise RuntimeError('External event missed simulation-time tolerance')
                    event.update(status='applied',observed_at_s=elapsed)
                    if event['type']=='connection_loss':
                        f=next(f for f in flights if f.v.serial==event['vehicle']); f.connected=False
                        # Freeze local target in place until the coordinator reconnects.
                        if f.mode in ('takeoff','survey') and f.common(): f.aim(f.common())
                    elif event['type']=='connection_restore':
                        next(f for f in flights if f.v.serial==event['vehicle']).connected=True
                    elif event['type']=='common_return':
                        for f in flights:
                            if f.mode!='finished': f.return_home('common',obstacles,elapsed,records)
                    records.append({'event':event['type'],'elapsed_s':elapsed,'vehicle':event.get('vehicle')})
            for f in flights:
                if f.mode=='finished': continue
                v=f.v; estimate=f.common(); truth=scene.pose(v.model)
                if not estimate or not truth: raise RuntimeError(f'{v.serial} missing pose stream')
                delta=elapsed-f.last_energy; f.last_energy=elapsed
                f.battery=max(0,f.battery-max(0,delta)*float(row['nominal_energy_pp_per_sim_second']))
                status=v.messages.get('ESTIMATOR_STATUS')
                accuracy=getattr(status,'pos_horiz_accuracy',None)
                f.uncertainty=accuracy if isinstance(accuracy,float) and math.isfinite(accuracy) and accuracy>=0 else None
                battery=v.messages.get('BATTERY_STATUS') or v.messages.get('SYS_STATUS')
                reading=getattr(battery,'battery_remaining',None)
                if reading is not None and 0<=reading<=100: f.actual_battery=reading
                if v.armed() and elapsed>5 and f.actual_battery is not None and abs(f.actual_battery-f.battery)>4:
                    raise RuntimeError(f'{v.serial} PX4 battery differs from configured consumption model: {f.actual_battery} vs {f.battery:.2f}')
                if elapsed-last_sample>=.5:
                    error=math.dist(estimate[:2],truth[:2]); f.error_sum+=error**2; f.samples+=1
                    measurements.writerow([elapsed,v.serial,*estimate,*truth,error,f.uncertainty,f.battery,f.actual_battery,f.connected,f.mode])
                if not v.armed():
                    if f.mode=='land':
                        if math.dist(truth[:2],f.launch[:2])<=TRUTH_CELL_RADIUS_M and abs(truth[2])<.5: f.landing=stamp()
                        else: f.reason='landing_outside_safe_point'
                    else: f.reason='unexpected_disarm'
                    f.mode='finished'; continue
                if f.battery<=0:
                    f.reason='modeled_energy_depleted'; v.command(verify.MAV.MAV_CMD_NAV_LAND); v.target=None; f.mode='land'; continue
                if not f.connected and f.mode in ('takeoff','survey'): continue
                if f.mode in ('takeoff','survey') and not v.offboard():
                    f.reason='offboard_lost'; v.command(verify.MAV.MAV_CMD_NAV_LAND); v.target=None; f.mode='land'; continue
                if f.mode=='takeoff':
                    if abs(estimate[2]+f.altitude)<=.6: f.mode='survey'
                    else: continue
                if f.mode=='survey':
                    home=route(estimate[:2],f.launch[:2],obstacles)
                    return_cost=math.inf if home is None else (path_length(estimate[:2],home)/SPEED_MPS+8)*float(row['nominal_energy_pp_per_sim_second'])
                    margin=None if f.uncertainty is None else RESERVE_PP+UNCERTAINTY_WEIGHT*f.uncertainty
                    threshold=20 if row['energy_method']=='fixed_20' else (return_cost+margin if margin is not None else None)
                    if threshold is None: raise RuntimeError(f'{v.serial} uncertainty missing for energy decision')
                    if elapsed-f.last_decision>=1:
                        records.append({'event':'energy_evaluation','vehicle':v.serial,'elapsed_s':elapsed,'north_m':estimate[0],'east_m':estimate[1],'down_m':estimate[2],'uncertainty_m':f.uncertainty,'battery_pct':f.battery,'px4_battery_pct':f.actual_battery,'return_cost_pp':return_cost if math.isfinite(return_cost) else None,'margin_pp':margin,'threshold_pct':threshold if math.isfinite(threshold) else None,'method':row['energy_method'],'decision':'leave' if f.battery<threshold else 'continue'})
                        f.last_decision=elapsed
                    if f.battery<threshold or not f.cells and not f.current:
                        reason='energy' if f.battery<threshold else 'route_complete'
                        records.append({'event':'energy_decision','vehicle':v.serial,'elapsed_s':elapsed,'battery_pct':f.battery,'return_cost_pp':return_cost if math.isfinite(return_cost) else None,'margin_pp':margin,'threshold_pct':threshold if math.isfinite(threshold) else None,'method':row['energy_method'],'reason':reason})
                        if reason=='energy' and row['handoff_enabled']=='True':
                            leftovers=list(f.cells)+([f.current] if f.current else [])
                            for cell in leftovers:
                                candidates=[]
                                for candidate in flights:
                                    p=candidate.common()
                                    if candidate is f or candidate.mode!='survey' or not candidate.connected or p is None or candidate.uncertainty is None or candidate.uncertainty>MAX_UNCERTAINTY_M: continue
                                    to_cell=route(p[:2],cell[2:],obstacles); to_home=route(cell[2:],candidate.launch[:2],obstacles)
                                    if to_cell is None or to_home is None: continue
                                    seconds=(path_length(p[:2],to_cell)+path_length(cell[2:],to_home))/SPEED_MPS+8+(len(candidate.cells)+1)*CELL_SCAN_S
                                    reserve=candidate.battery-seconds*float(row['nominal_energy_pp_per_sim_second'])-RESERVE_PP-UNCERTAINTY_WEIGHT*candidate.uncertainty
                                    if reserve>=0 and elapsed+seconds<=180: candidates.append((seconds,-reserve,candidate.v.serial,candidate))
                                if candidates:
                                    seconds,neg_reserve,_,candidate=min(candidates,key=lambda x:x[:3]); candidate.cells.append(cell); handed_off.add(cell[:2]); records.append({'event':'handoff','cell':cell[:2],'old_owner':v.serial,'new_owner':candidate.v.serial,'elapsed_s':elapsed,'predicted_finish_s':elapsed+seconds,'reserve_pp':-neg_reserve})
                                else: records.append({'event':'handoff_failed','cell':cell[:2],'old_owner':v.serial,'elapsed_s':elapsed,'reason':'no_eligible_candidate'})
                        f.cells.clear(); f.return_home(reason,obstacles,elapsed,records)
                    elif f.current is None:
                        f.current=f.cells.popleft(); f.scan_started=None; p=route(estimate[:2],f.current[2:],obstacles)
                        if p is None: f.reason='no_safe_cell_path'; f.return_home('route_blocked',obstacles,elapsed,records)
                        else: f.path=deque(p)
                if f.mode in ('survey','return'):
                    if f.path:
                        target=f.path[0]; f.aim((*target,-f.altitude))
                        if math.dist(estimate[:2],target)<=CELL_RADIUS_M: f.path.popleft()
                    elif f.mode=='survey' and f.current:
                        f.aim((*f.current[2:],-f.altitude))
                        if math.dist(estimate[:2],f.current[2:])>CELL_RADIUS_M:
                            f.scan_started=None
                        elif f.scan_started is None:
                            f.scan_started=elapsed
                        elif elapsed-f.scan_started>=CELL_SCAN_S:
                            if math.dist(truth[:2],f.current[2:])<=TRUTH_CELL_RADIUS_M: visited.add(f.current[:2])
                            records.append({'event':'cell_arrival','vehicle':v.serial,'cell':f.current[:2],'elapsed_s':elapsed,'truth_distance_m':math.dist(truth[:2],f.current[2:]),'verified':f.current[:2] in visited})
                            f.current=None
                    elif f.mode=='return':
                        f.mode='land'; v.command(verify.MAV.MAV_CMD_NAV_LAND);v.target=None
            if elapsed-last_sample>=.5: last_sample=elapsed
        deadline_met=all(f.mode=='finished' for f in flights) and elapsed<=DEADLINE_S
        for f in flights:
            if f.mode!='finished': f.reason='deadline_exceeded'
        outcomes=[f.outcome() for f in flights]
        success=len(visited)==len(cells) and deadline_met and all(v['classification'] in ('early_return','common_return') for v in outcomes)
        return {'outcome':'success' if success else 'mission_failure','reason':'coverage_and_return_complete' if success else 'coverage_or_safe_return_or_deadline_unmet','data_complete':True,'elapsed_sim_s':elapsed,'cells_total':len(cells),'cells_visited':len(visited),'deadline_met':deadline_met,'vehicles':outcomes,'handed_off_cells':len(handed_off)}
    except (Exception,KeyboardInterrupt) as exc:
        return {'outcome':'technical_interruption','reason':f'{type(exc).__name__}: {exc}','data_complete':False,'elapsed_sim_s':elapsed}
    finally:
        for f in flights:
            if f.v.armed(): f.v.command(verify.MAV.MAV_CMD_NAV_LAND)
        for p in reversed(processes): stop(p)
        for f in flights: f.v.link.close()
        stop(world)
        if saved_partition is None: os.environ.pop('GZ_PARTITION',None)
        else: os.environ['GZ_PARTITION']=saved_partition


def run_one(row, number, version, design, package, output, work):
    started=stamp(); records=[]
    events=[{'type':p['type'],'vehicle':p.get('vehicle'),'scheduled_s':p['at_s'],'status':None,'observed_at_s':None} for p in json.loads(row['external_events_json'])]
    directory=Path(tempfile.mkdtemp(prefix=f"{row['run_key']}-attempt-{number}-",dir=work)).resolve()
    measurement_path=directory/'measurements.csv'
    with measurement_path.open('w',newline='') as handle:
        writer=csv.writer(handle); writer.writerow(['elapsed_sim_s','vehicle','north_m','east_m','down_m','truth_north_m','truth_east_m','truth_down_m','horizontal_error_m','horizontal_uncertainty_m','model_battery_pct','px4_battery_pct','connected','state'])
        try:
            result=launch_session(row,package,directory,design,events,records,writer)
        except (Exception, KeyboardInterrupt) as exc:
            result={'outcome':'technical_interruption','reason':f'{type(exc).__name__}: {exc}','data_complete':False,'elapsed_sim_s':0}
    elapsed=result['elapsed_sim_s']
    for event in events:
        if event['status'] is None:
            if event['scheduled_s']>elapsed: event['status']='not_reached'
            else: event.update(status='skipped',reason=result['reason'])
    destination=output/f"{row['run_key']}--attempt-{number}.json"
    record={'schema_version':1,'design_version':design['design_version'],'run_id':row['run_key'],'attempt_no':number,'version':version,'settings':effective_settings(row),'started_at':started,'finished_at':stamp(),'events':events,'result':result,'observations':records,'measurement_file':str(measurement_path.relative_to(work))}
    publish(destination,record)
    print(row['run_key'],number,result['outcome'],result['reason'],flush=True)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--px4-package',type=Path,required=True)
    parser.add_argument('--results-dir',type=Path,required=True)
    parser.add_argument('--work-dir',type=Path,required=True)
    parser.add_argument('--pilot-group',default='open-easy-101')
    parser.add_argument('--all',action='store_true')
    parser.add_argument('--pilot-results',type=Path)
    parser.add_argument('--version',required=True)
    parser.add_argument('--run-id', help=argparse.SUPPRESS)
    parser.add_argument('--attempt-no',type=int,help=argparse.SUPPRESS)
    args=parser.parse_args()
    expected=read_manifest(ROOT/'run-matrix.csv'); design=json.loads((ROOT/'design.json').read_text())
    if args.run_id:
        if args.run_id not in expected or not args.attempt_no:
            parser.error('Invalid child run identity')
        result=run_one(expected[args.run_id],args.attempt_no,args.version,design,args.px4_package.resolve(),args.results_dir.resolve(),args.work_dir.resolve())
        return int(result['outcome']=='technical_interruption')
    if args.all:
        if args.pilot_results is None: parser.error('--all requires --pilot-results')
        pilot=audit(expected,design,args.pilot_results,args.version)
        matching=[r for r in pilot['runs'] if r['group_key']==args.pilot_group]
        if len(matching)!=4 or any(r['status']!='valid_result' for r in matching) or pilot['issues']:
            parser.error('All four pilot configurations must have valid, audited results before the full study')
    selected=[row for row in expected.values() if args.all or row['group_key']==args.pilot_group]
    if not selected: parser.error('Unknown pilot group')
    args.results_dir.mkdir(parents=True,exist_ok=True);args.work_dir.mkdir(parents=True,exist_ok=True)
    with (args.work_dir/'lock').open('a') as lock:
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        interrupted=False
        for row in selected:
            report=audit(expected,design,args.results_dir,args.version)
            if report['issues']: raise RuntimeError(f"Audit issues before next run: {report['issue_counts']}")
            prior=next(r for r in report['runs'] if r['run_id']==row['run_key'])
            if prior['status']=='valid_result': print('SKIP',row['run_key'],flush=True); continue
            if prior['status']=='invalid_or_incomplete': raise RuntimeError('Invalid prior attempt requires review')
            child=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--px4-package',str(args.px4_package),'--results-dir',str(args.results_dir),'--work-dir',str(args.work_dir),'--version',args.version,'--run-id',row['run_key'],'--attempt-no',str(prior['attempt_files']+1)])
            if child.returncode:
                interrupted=True
                if args.all: return 1
    return int(interrupted)


if __name__=='__main__':
    raise SystemExit(main())
