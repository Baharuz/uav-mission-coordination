# Rescue Swarm Gazebo worlds (2.3–2.4)

All maps use Gazebo Harmonic and the same PX4 default-world physics, magnetic
field, and ENU origin. All use the internal world name `default` so the existing
PX4 spawn configuration and odometry topic names remain compatible. Use separate
Gazebo partitions if both are open at once.

- `rescue_open.sdf` — obstacle-free ground with three visual launch markers.
- `rescue_obstacles.sdf` — the same ground and markers plus three buildings,
  a wall, and two rubble blocks. Each obstacle has matching visual and collision
  geometry. The models are local SDF primitives and require no asset download.

Coordinates are in meters in the Gazebo ENU frame (east, north, up).

| Launch marker | East | North |
|---|---:|---:|
| UAV-001 | 0 | 0 |
| UAV-002 | 8 | 0 |
| UAV-003 | 0 | 8 |

| Obstacle | East | North | Width (E) | Depth (N) | Height |
|---|---:|---:|---:|---:|---:|
| West building | -4 | 7 | 4 | 6 | 5 |
| East building | 9 | 10 | 4 | 5 | 7 |
| North building | 4 | 19 | 6 | 4 | 6 |
| Wall | 4 | 9 | 0.45 | 5 | 2.5 |
| Rubble A | 2 | 13 | 1.5 | 1.1 | 0.9 |
| Rubble B | 6 | 15 | 2 | 1.4 | 1.3 |

## Open in 3D

From the repository root, run one of the following commands:

```bash
GZ_PARTITION=rescue-open gz sim -r simulation/worlds/rescue_open.sdf
GZ_PARTITION=rescue-obstacles gz sim -r simulation/worlds/rescue_obstacles.sdf
```

Close the first world before opening the second for a sequential demonstration.
No vehicles are automatically spawned or armed by these map files. The existing
PX4 SITL launch workflow can spawn x500 models at the markers using
`PX4_GZ_WORLD=default`, the selected world file and its matching partition.
Obstacle avoidance and flight performance under these conditions are tested separately.

## Difficulty sets (2.4)

The three sets retain the same physics, ENU origin, and launch positions. The obstacle-free map is a separate reference. The
geometry is authored deterministically and is recorded in
[`difficulty.json`](difficulty.json). A Gazebo seed of 42 is recorded as a
common initial value for these previews; the geometry itself does not depend on
the seed.

| Level | World | Obstacles | Map footprint occupied | Survey footprint occupied | Max height |
|---|---|---:|---:|---:|---:|
| Reference | `rescue_open.sdf` | 0 | 0% | 0% | — |
| Easy | `rescue_easy.sdf` | 2 | 3.82% | 3.06% | 5 m |
| Medium | `rescue_obstacles.sdf` | 6 | 11.12% | 7.22% | 7 m |
| Hard | `rescue_dense.sdf` | 12 | 15.18% | 9.07% | 7 m |

Easy contains the west building and rubble A. Medium adds two buildings,
a wall and another rubble block. Hard adds another building, two walls and
three rubble blocks. All launch pads remain clear.

The map footprint is the same 24 × 28 m rectangle for each level (east -8
to 16, north -4 to 24). The survey footprint is the Stage B 6 × 9 m area
(east 0 to 6, north 5 to 14). Occupancy is the union of the collision boxes'
horizontal projections clipped to each rectangle. This is a geometric
measure of ground coverage, independent of flight altitude. The levels are
design hypotheses based on obstacle count, placement and footprint; actual
difficulty must be measured by subsequent flight experiments, including
clearance, collision, path length and mission completion.

Open the easy map in 3D:

```bash
GZ_PARTITION=rescue-easy gz sim -r --seed 42 simulation/worlds/rescue_easy.sdf
```

Open the 3D hard map from the repository root:

```bash
GZ_PARTITION=rescue-hard gz sim -r --seed 42 simulation/worlds/rescue_dense.sdf
```

## Validate SDF

```bash
gz sdf -k simulation/worlds/rescue_open.sdf
gz sdf -k simulation/worlds/rescue_easy.sdf
gz sdf -k simulation/worlds/rescue_obstacles.sdf
gz sdf -k simulation/worlds/rescue_dense.sdf
```
