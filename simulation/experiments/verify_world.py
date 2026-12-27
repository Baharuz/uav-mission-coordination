"""Validate the obstructed Gazebo world and wind command service before a live study."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import time

from sitl_runner import ROOT, Scene, build_world, clear, grid, route
from verify_reset_resume import spawn, stop
from gz.msgs10.empty_pb2 import Empty
from gz.msgs10.wind_pb2 import Wind


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--px4-package',type=Path,required=True)
    parser.add_argument('--work-dir',type=Path,required=True)
    args=parser.parse_args()
    package=args.px4_package.resolve()
    args.work_dir.mkdir(parents=True,exist_ok=True)
    directory=Path(tempfile.mkdtemp(prefix='obstructed-world-',dir=args.work_dir)).resolve()
    design=json.loads((ROOT/'design.json').read_text())
    obstacles=next(m['obstacles'] for m in design['maps'] if m['id']=='obstructed')
    cells=[cell[2:] for cell in grid(design)]
    assert all(clear(cell,obstacles) for cell in cells)
    assert all(route(start,finish,obstacles) for start in [(0,0),(0,8),(8,0),*cells] for finish in cells)
    print('PASS: 16 cell centers and 304 obstacle-map routes',flush=True)
    world,models=build_world(package,directory,obstacles)
    os.environ.update({'GZ_PARTITION':f'atlas-world-check-{directory.name}',
                       'GZ_SIM_RESOURCE_PATH':f'{models}:{package}/share/gz/models:{package}/share/gz/worlds',
                       'GZ_SIM_SERVER_CONFIG_PATH':str(package/'share/gz/server.config'),
                       'GZ_SIM_SYSTEM_PLUGIN_PATH':str(package/'lib/gz/plugins')})
    process=spawn(['gz','sim','-s','-r','--seed','101',str(world)],directory,os.environ.copy(),directory/'gazebo.log')
    try:
        scene=Scene([])
        deadline=time.monotonic()+20
        while scene.clock is None and time.monotonic()<deadline:
            time.sleep(.1)
        if scene.clock is None:
            raise RuntimeError('Gazebo world clock unavailable')
        loaded=subprocess.check_output(['gz','model','--list'],text=True,timeout=10)
        if not all(obstacle['id'] in loaded for obstacle in obstacles):
            raise RuntimeError(f'Obstacle entities missing: {loaded}')
        print('PASS: four physical obstacle entities loaded',flush=True)
        for speed in (2.0,4.0,1.0):
            scene.wind(speed)
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                time.sleep(.2)
                ok,response=scene.node.request('/world/default/wind_info',Empty(),Empty,Wind,1000)
                if ok and response.enable_wind and math.isclose(response.linear_velocity.x,speed,abs_tol=.001):
                    print(f'PASS: commanded east wind {speed:.1f} m/s, Gazebo service {response.linear_velocity.x:.1f} m/s',flush=True)
                    break
            else:
                raise RuntimeError(f'Wind service did not confirm {speed} m/s')
    finally:
        stop(process)


if __name__=='__main__':
    main()
