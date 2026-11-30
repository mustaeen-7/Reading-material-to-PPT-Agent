# Costmaps and Environmental Representation

## Learning objectives

After working through this reading you will be able to:

- explain what a **costmap** represents and why Nav2 uses it;
- distinguish an occupancy-grid **map** from a navigation **costmap**;
- describe the **global** and **local** costmaps;
- explain the roles of the static-map information, sensor observations, **inflation** and obstacle representation;
- explain how LiDAR observations contribute obstacle information;
- relate the robot's **footprint or radius** to obstacle clearance;
- describe costmap **resolution, dimensions, update frequency and frames** at a conceptual level;
- visualise costmaps in RViz2 and inspect the relevant topics and parameters;
- explain how costmap configuration influences navigation behaviour and diagnose common costmap problems.

## Prerequisites and assumptions

- **Ubuntu 22.04 LTS** with **ROS2 Humble** (Desktop) and **Nav2**:

  ```bash
  sudo apt install ros-humble-navigation2 ros-humble-nav2-bringup
  ```

  (Package names follow the usual `ros-humble-<package>` pattern; confirm with `apt-cache policy ros-humble-navigation2`.)
- **The Module 3 simulation**: Gazebo Classic 11 with the `amr_sim` package and the `scout` robot (workspace `/home/nxtwave/robot_ws/amr_ws` in the Module 3 materials; use your own path if it differs). In every terminal:

  ```bash
  source /opt/ros/humble/setup.bash
  source /usr/share/gazebo/setup.sh
  source ~/robot_ws/amr_ws/install/setup.bash        # your workspace's install folder
  ```

  Start it with `ros2 launch amr_sim bringup.launch.py` (lab world, `scout` at x = −3.0 m, y = 0.5 m facing +x). **Use `bringup.launch.py`, not `whole_system.launch.py`, in this module**: the safety layer of `whole_system.launch.py` publishes `/cmd_vel` itself, and Nav2 must be the only publisher of `/cmd_vel` (explained in Unit 2).
- **What Module 3 documents about the robot:** LiDAR on `/scan` (10 Hz, 360 beams, range 0.12 to 8.0 m, frame `lidar_link`); odometry on `/odom` with the transform `odom → base_link`; velocity commands read from `/cmd_vel` (`geometry_msgs/msg/Twist`); the base frame is `base_link` (there is no `base_footprint`); simulated time on `/clock`. The chassis is 0.40 m × 0.28 m and the robot is **0.38 m wide over the wheels**; the corner of the chassis is 0.244 m from `base_link`, which is the radius of the smallest circle around the robot.
- **What Module 4 provides:** a saved map `~/maps/lab/lab_v1.yaml` (with `lab_v1.pgm` beside it) of the Module 3 lab, built from the default spawn, so the **map frame's origin is the spawn pose**: a Gazebo world position `(x, y)` is at about `(x + 3.0, y − 0.5)` in the map. AMCL localisation was introduced with `nav2_bringup`'s `localization_launch.py` and a parameter file copy at `~/nav2_config/localization_params.yaml`.
- **The lab** (Module 3): an 8 m × 6 m room with a dividing wall that has a **0.9 m doorway**, a **0.95 m corridor** in the south-east corner, two pillars, a barrel and a crate. The gap between `pillar_2` and the east wall is **0.55 m**, which Module 3 marked as deliberately too tight for the robot.
- **Names are never assumed.** The examples use the Module 3 names; each unit shows how to check the real ones, so other robots can adapt the commands.
- **Terminal plan:** **Terminal 1** simulation, **Terminal 2** Nav2, **Terminal 3** RViz2, **Terminal 4** inspection and goals, **Terminal 5** extra tools.
- The author of this module has **not run** the simulation, ROS2 or Nav2, and could not consult the online documentation. Commands, package names, action definitions, parameter names and default values come from the author's knowledge of ROS2 Humble and Nav2 and **must be confirmed on your system** (each unit shows how). All terminal outputs are **examples**; no result, screenshot or successful navigation is claimed.

Specific to this unit:

- Nav2 is running and ready (Unit 2): all lifecycle nodes `active [3]`, the robot localised, RViz2 started with the Nav2 view and simulated time.
- Package: `ros-humble-nav2-costmap-2d` is part of the Nav2 installation. This unit does not teach costmap tuning or the writing of sensor plugins; it teaches how to **read** costmaps.
- For the activity, the Module 3 `obstacle_box` model must be installed with `amr_sim` (Module 3, Part 6).

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, goal positions and file names are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

Default parameter values quoted below are those of the `nav2_params.yaml` that typically ships with Nav2 for Humble. **Confirm them in your own copy** (section 8 shows how).

---

## 1. Introduction and motivation

A map from the SLAM module only says where the walls were when the map was made. A robot needs more than that to drive safely. It must keep **clear of walls by at least its own size**, it must **notice a box someone put in the corridor after the map was made**, and it must prefer routes that keep away from obstacles rather than skimming past them. Nav2 represents all of this in a **costmap**: a grid that says, for every place, how costly or forbidden it is for the robot to be there.

## 2. Map versus costmap

| | **Occupancy-grid map** | **Costmap** |
|---|---|---|
| Purpose | records the environment | tells the planner and controller where the robot may go |
| Made by | SLAM, saved to files (`.pgm`/`.yaml`) | Nav2, **continuously**, while navigating |
| Values | unknown (−1), free (0), occupied (100) | a **range of costs**: free, a gradient near obstacles, and forbidden |
| Contains | walls as they were mapped | map walls **plus** current sensor observations **plus** a safety margin around obstacles |
| Changes while running? | no | yes (new obstacles appear and disappear) |
| Robot size | ignored | built in (through the robot footprint or radius) |

## 3. Cost values

Inside Nav2 each cell has a cost from 0 to 254, with 255 meaning "no information":

| Cost | Name | Meaning |
|---|---|---|
| 0 | free | no obstacle nearby |
| 1 to 252 | inflated | between free and dangerous: higher the nearer an obstacle |
| 253 | inscribed | the robot's centre here would put the robot's edge on an obstacle: **never allowed** (for a circular robot) |
| 254 | lethal | an obstacle occupies the cell |
| 255 | no information | unknown space |

When a costmap is published as a `nav_msgs/msg/OccupancyGrid` for display, the values are rescaled to the usual 0 to 100 range: about 0 free, 1 to 98 the inflated gradient, 99 inscribed, 100 lethal and −1 unknown.

## 4. Layers and the two costmaps

A costmap is built from **layers**, each adding its information:

| Layer | What it adds |
|---|---|
| **static layer** | the obstacles of the saved map (walls, pillars) |
| **obstacle layer** (or voxel layer) | obstacles currently seen by the sensors, for example the LiDAR |
| **inflation layer** | a margin around every obstacle: high cost close to it, falling to zero further away |

Nav2 uses **two** costmaps:

| | **Global costmap** | **Local costmap** |
|---|---|---|
| Used by | the **planner server** (whole-route planning) | the **controller server** (obstacle avoidance while driving) |
| Frame | `map` | `odom` |
| Extent | the whole map | a small **rolling window** that moves with the robot (typically 3 m × 3 m) |
| Layers (default file) | static, obstacle, inflation | voxel (sensor), inflation; no static layer |
| Update rate | slow (about 1 Hz) | fast (about 5 Hz) |
| Question it answers | "Which route avoids the known walls?" | "Is something in my way right now, and how do I steer around it?" |

**Why two?** Planning a long route across a big map does not need fast updates; steering around a person who just stepped in front of the robot does. And the local costmap works in the smooth `odom` frame, so a jump in the localisation (the `map → odom` correction) does not make nearby obstacles jump.

## 5. How the LiDAR contributes

The obstacle (or voxel) layer subscribes to the scan (`/scan`) and does two things for each beam:

- **marking:** the cell where the beam ended is marked as an obstacle (lethal);
- **clearing (ray tracing):** the cells the beam passed through are cleared, so an obstacle that has gone disappears.

The relevant settings are in an **observation source** entry for the scan (the key names are standard Nav2 names; the values are typical defaults):

```yaml
obstacle_layer:
  plugin: "nav2_costmap_2d::ObstacleLayer"
  observation_sources: scan
  scan:
    topic: /scan
    data_type: "LaserScan"
    marking: True
    clearing: True
    obstacle_max_range: 2.5
    raytrace_max_range: 3.0
```

(An illustrative excerpt of the shipped file; confirm in yours.) Two consequences for the Module 3 LiDAR, whose range is 8.0 m:

- With `obstacle_max_range: 2.5`, an obstacle is added to the costmap only when it is within about 2.5 m, even though the LiDAR sees further.
- The LiDAR marks only the **faces it can see**. A box seen from one side appears as a line or an L-shape in the costmap, not as a filled square; the costmap does not know its back.

The scan frame (`lidar_link`) must have a transform to the costmap frame, or the observations are dropped: another reason why the transform chain matters.

## 6. Robot size and clearance: footprint, radius and inflation

The costmap cannot let the robot's **centre** go where its **body** would hit something, so each obstacle is inflated by the robot's size. The size is given as a **robot radius** (a circle) or a **footprint** (a polygon) in the costmap parameters. Using the simpler radius:

- The **inscribed radius** is the radius of the largest circle that fits inside the robot: for a circular model, the radius.
- The **circumscribed radius** is the radius of the smallest circle that contains the robot.

For the Module 3 `scout` (chassis 0.40 m × 0.28 m, 0.38 m wide over the wheels): the half-width over the wheels is 0.19 m, and the chassis corner is `√(0.20² + 0.14²) = 0.244 m` from `base_link`. Using `robot_radius: 0.25` (the next round value above the corner distance) makes the costmap treat the robot as a circle that covers the whole body, so the robot can turn on the spot without any part touching an obstacle.

The inflation layer adds a cost gradient beyond that radius. Two settings control it: `inflation_radius` (how far the gradient extends; default 0.55 m) and `cost_scaling_factor` (how quickly it falls; default 3.0). For a distance `d` from an obstacle, beyond the inscribed radius `r`:

```text
cost = 252 · exp(−scaling · (d − r))      for r < d ≤ inflation_radius,  and 0 beyond
```

**Example values** for `r = 0.25 m`, `inflation_radius = 0.55 m`, scaling 3.0, calculated with the formula (not read from Nav2):

```text
inflation cost (inscribed 0.25 m, inflation radius 0.55 m, scaling 3.0):
  0.25 m from the obstacle -> 253
  0.30 m from the obstacle -> 216
  0.35 m from the obstacle -> 186
  0.40 m from the obstacle -> 160
  0.45 m from the obstacle -> 138
  0.50 m from the obstacle -> 119
  0.55 m from the obstacle -> 102
  0.60 m from the obstacle -> 0
centre of a gap, cost from either wall:
  doorway 0.90 m     centre 0.450 m from each wall -> 138
  corridor 0.95 m    centre 0.475 m from each wall -> 128
  pillar gap 0.55 m  centre 0.275 m from each wall -> 233
```

Reading it: cost is highest right at the robot's radius and falls to 0 at 0.55 m. The planner prefers low-cost cells, so paths **keep away from walls where there is room**, but still pass through narrow places when they must.

### The lab's gaps in cost terms

The last lines show the cost at the **centre** of three gaps in the Module 3 lab. They tell you whether the planner can use them:

| Gap | Width | Distance from centre to each wall | Computed cost at the centre | Reading |
|---|---|---|---|---|
| doorway | 0.90 m | 0.450 m | 138 | passable, moderately costly |
| south-east corridor | 0.95 m | 0.475 m | 128 | passable, moderately costly |
| `pillar_2` to east wall | 0.55 m | 0.275 m | 233 | passable only at a very high cost: the robot's circle (diameter 0.50 m) has only 0.05 m to spare |

(Computed expectations for the default inflation values and `robot_radius` 0.25; not measurements.) The last row is the gap that Module 3 marked as **too tight** on purpose. Whether Nav2 plans through it is something you will predict and then observe in the activity.

## 7. Resolution, dimensions, update frequency and frames

Conceptually, the main settings of a costmap are:

| Setting | Meaning | Typical default (Humble) |
|---|---|---|
| `resolution` | cell size in metres | 0.05 |
| `width`, `height` (local costmap) | size of the rolling window in metres | 3 and 3 |
| (global costmap size) | follows the map | — |
| `update_frequency` | how often the costmap is recomputed (Hz) | global 1.0, local 5.0 |
| `publish_frequency` | how often it is published for display (Hz) | global 1.0, local 2.0 |
| `global_frame` | the frame the costmap lives in | global `map`, local `odom` |
| `robot_base_frame` | the robot frame | must be `base_link` here |
| `rolling_window` | whether the grid moves with the robot | local `true` |
| `track_unknown_space` | whether unknown cells are tracked separately | global `true` |
| `robot_radius` or `footprint` | the robot's size | default is for another robot; `0.25` here |
| `plugins` | the layers, in order | global: static, obstacle, inflation; local: voxel, inflation |

How they affect behaviour, in words:

- A **finer resolution** gives a more detailed picture but needs more computation. Matching the map's resolution (0.05 m) is a sensible default.
- A **slow update** makes the local costmap react late to new obstacles; a **very fast** one wastes computation.
- A **larger robot radius or inflation** keeps the robot further from walls but can close doorways: a gap narrower than `2 × robot_radius` is forbidden.
- A **wrong frame** makes observations land in the wrong place, or be dropped.

---

## 8. Inspect costmaps: topics and parameters

```bash
# Terminal 4
ros2 topic list | grep costmap
ros2 topic info /local_costmap/costmap -v
ros2 topic echo /local_costmap/costmap --once --no-arr
ros2 param list /local_costmap/local_costmap
ros2 param get /local_costmap/local_costmap robot_radius
ros2 param get /local_costmap/local_costmap resolution
ros2 param get /local_costmap/local_costmap update_frequency
ros2 param get /global_costmap/global_costmap inflation_layer.inflation_radius
ros2 param get /global_costmap/global_costmap inflation_layer.cost_scaling_factor
```

- The costmap topics are `nav_msgs/msg/OccupancyGrid` (for example `/global_costmap/costmap` and `/local_costmap/costmap`), so `ros2 topic echo --no-arr` shows the header and the `info` block (resolution, width, height, origin) as in the SLAM module.
- Costmap nodes are named `/global_costmap/global_costmap` and `/local_costmap/local_costmap`, so the parameter commands name them; layer settings carry the layer name as a prefix (for example `inflation_layer.inflation_radius`).
- The footprint is also published, for display: `/global_costmap/published_footprint` and `/local_costmap/published_footprint` (`geometry_msgs/msg/PolygonStamped`).
- Two services clear the obstacle information: `/local_costmap/clear_entirely_local_costmap` and `/global_costmap/clear_entirely_global_costmap` (type `nav2_msgs/srv/ClearEntireCostmap`; check with `ros2 service list -t | grep costmap`). Nav2's recovery behaviours use them too.

**Counting cost bands.** A short script counts the cells in each band of one costmap message, so you can compare costmaps numerically. Save as `costmap_summary.py` (it subscribes with the default QoS, which works with costmaps because they are published repeatedly):

```python
import rclpy
from nav_msgs.msg import OccupancyGrid
from rclpy.node import Node


class CostmapSummary(Node):
    """Print how many cells of one costmap message fall into each cost band, then stop."""

    def __init__(self):
        super().__init__('costmap_summary')
        self.declare_parameter('topic', '/local_costmap/costmap')
        topic = self.get_parameter('topic').get_parameter_value().string_value
        self.done = False
        self.create_subscription(OccupancyGrid, topic, self.on_costmap, 1)
        self.get_logger().info(f'Waiting for one message on {topic}')

    def on_costmap(self, msg):
        data = msg.data
        unknown = sum(1 for v in data if v == -1)
        free = sum(1 for v in data if v == 0)
        lethal = sum(1 for v in data if v == 100)
        near = sum(1 for v in data if 99 <= v < 100)
        inflated = sum(1 for v in data if 1 <= v <= 98)
        info = msg.info
        print(f'frame_id : {msg.header.frame_id}')
        print(f'size     : {info.width} x {info.height} cells, {info.resolution} m/cell')
        print(f'origin   : ({info.origin.position.x:.2f}, {info.origin.position.y:.2f})')
        print(f'cells    : unknown={unknown} free={free} inflated(1-98)={inflated} '
              f'inscribed(99)={near} lethal(100)={lethal}')
        self.done = True


def main(args=None):
    rclpy.init(args=args)
    node = CostmapSummary()
    while rclpy.ok() and not node.done:
        rclpy.spin_once(node, timeout_sec=0.5)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
```

```bash
python3 costmap_summary.py --ros-args -p topic:=/local_costmap/costmap
python3 costmap_summary.py --ros-args -p topic:=/global_costmap/costmap
```

(The syntax of the script was checked; it was **not run** with ROS2.)

## 9. Visualise costmaps in RViz2

The Nav2 default view (`nav2_default_view.rviz`) already contains the costmap displays. To add them by hand, or if your view lacks them:

1. Add → By topic → `/global_costmap/costmap` → **Map**; set the **Color Scheme** to `costmap`.
2. Add → By topic → `/local_costmap/costmap` → **Map**; Color Scheme `costmap`.
3. Add the footprint displays (`/local_costmap/published_footprint`, a **Polygon** display) to see the robot outline.
4. Keep the Fixed Frame at `map`, with simulated time enabled for RViz2.

How to read the colours (with the `costmap` colour scheme): cells near an obstacle are bright (the gradient from the inflation layer), the obstacle itself the brightest, free space dark or transparent. Switch the displays on and off to compare the **global** costmap (the whole map, static walls plus obstacles) with the **local** costmap (a small window around the robot).

## 9A. Code: the costmap tools in the package

The two small tools of this unit become part of the package.

### `amr_sim/costmap_stats.py`

This is the `costmap_summary.py` of section 8, packaged. It counts the cells of one costmap message in each cost band:

```python
import rclpy
from nav_msgs.msg import OccupancyGrid
from rclpy.node import Node


def cost_bands(data):
    """Number of cells in each band of a costmap given as OccupancyGrid values."""
    return {
        'unknown': sum(1 for v in data if v == -1),
        'free': sum(1 for v in data if v == 0),
        'inflated(1-98)': sum(1 for v in data if 1 <= v <= 98),
        'inscribed(99)': sum(1 for v in data if v == 99),
        'lethal(100)': sum(1 for v in data if v == 100),
    }


class CostmapStats(Node):
    """Print how many cells of one costmap message fall into each cost band, then stop."""

    def __init__(self):
        super().__init__('costmap_stats')
        self.declare_parameter('topic', '/local_costmap/costmap')
        topic = self.get_parameter('topic').value
        self.done = False
        self.create_subscription(OccupancyGrid, topic, self.on_costmap, 1)
        self.get_logger().info(f'Waiting for one message on {topic}')

    def on_costmap(self, msg):
        info = msg.info
        print(f'frame_id : {msg.header.frame_id}')
        print(f'size     : {info.width} x {info.height} cells, {info.resolution} m/cell')
        print(f'origin   : ({info.origin.position.x:.2f}, {info.origin.position.y:.2f})')
        print('cells    : ' + ' '.join(f'{k}={v}' for k, v in cost_bands(msg.data).items()))
        self.done = True


def main(args=None):
    rclpy.init(args=args)
    node = CostmapStats()
    while rclpy.ok() and not node.done:
        rclpy.spin_once(node, timeout_sec=0.5)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
```

```bash
ros2 run amr_sim costmap_stats --ros-args -p use_sim_time:=true -p topic:=/local_costmap/costmap
ros2 run amr_sim costmap_stats --ros-args -p use_sim_time:=true -p topic:=/global_costmap/costmap
```

Add to the `entry_points` of `setup.py`:

```python
            'costmap_stats = amr_sim.costmap_stats:main',
```

### `tools/inflation_table.py`: what will my inflation settings do?

Before changing `robot_radius`, `inflation_radius` or `cost_scaling_factor`, you can see the consequences on paper:

```python
#!/usr/bin/env python3
"""Print costmap inflation costs for a robot radius, an inflation radius and a scaling factor.

Usage: python3 tools/inflation_table.py [robot_radius] [inflation_radius] [cost_scaling_factor]
Example: python3 tools/inflation_table.py 0.25 0.55 3.0
"""
import math
import sys


def inflation_cost(distance, inscribed, inflation_radius, scaling):
    if distance <= 0.0:
        return 254
    if distance <= inscribed:
        return 253
    if distance <= inflation_radius:
        return int(252 * math.exp(-scaling * (distance - inscribed)))
    return 0


def main():
    values = [float(a) for a in sys.argv[1:4]]
    inscribed, inflation, scaling = (values + [0.25, 0.55, 3.0][len(values):])[:3]
    print(f'robot radius {inscribed} m, inflation radius {inflation} m, scaling {scaling}')
    print('distance from an obstacle -> cost (0 free ... 253 inscribed, 254 lethal)')
    steps = int(round((inflation + 0.1) / 0.05)) + 1
    for i in range(1, steps + 1):
        d = i * 0.05
        print(f'  {d:4.2f} m -> {inflation_cost(d, inscribed, inflation, scaling)}')
    print('\nCost at the centre of a gap (the lab\'s gaps):')
    for name, width in (('doorway', 0.90), ('corridor', 0.95), ('pillar_2 gap', 0.55)):
        cost = inflation_cost(width / 2, inscribed, inflation, scaling)
        verdict = 'forbidden' if width / 2 <= inscribed else 'passable'
        print(f'  {name:14} width {width:.2f} m -> centre cost {cost:3d}  ({verdict} for this radius)')


if __name__ == '__main__':
    main()
```

```bash
python3 tools/inflation_table.py 0.25 0.55 3.0      # robot radius, inflation radius, cost scaling factor
```

This output was produced by running exactly this tool with the default values (plain Python, no ROS2):

```text
robot radius 0.25 m, inflation radius 0.55 m, scaling 3.0
distance from an obstacle -> cost (0 free ... 253 inscribed, 254 lethal)
  0.05 m -> 253
  0.10 m -> 253
  0.15 m -> 253
  0.20 m -> 253
  0.25 m -> 253
  0.30 m -> 216
  0.35 m -> 186
  0.40 m -> 160
  0.45 m -> 138
  0.50 m -> 119
  0.55 m -> 102
  0.60 m -> 0
  0.65 m -> 0
  0.70 m -> 0

Cost at the centre of a gap (the lab's gaps):
  doorway        width 0.90 m -> centre cost 138  (passable for this radius)
  corridor       width 0.95 m -> centre cost 128  (passable for this radius)
  pillar_2 gap   width 0.55 m -> centre cost 233  (passable for this radius)
```

Read the table of costs to see how quickly the margin fades, and the last three lines to see whether the lab's gaps stay usable. Try `0.25 0.40 3.0` (a smaller inflation radius) or a radius of `0.28`, and see how the verdicts and costs change. The formula is the one given in section 6; the tool shows the result, not what Nav2 will plan.

> **Code status.** The Python files were syntax-checked, and their logic (argument parsing, file loading, calculations) was tested on a computer with the ROS2 libraries replaced by stand-ins. They were **not run with ROS2, Gazebo or Nav2**: expect to debug on the first real run.

---

## 10. Step-by-step practical activity: how is an obstacle represented?

**Purpose.** Observe the global and local costmaps and see how a new obstacle is represented.

**Prerequisites.** Nav2 running and ready (Unit 2); RViz2 showing the two costmaps; the `obstacle_box` model from Module 3.

1. **Terminal 4:** read the settings (section 8): robot radius, resolution, update frequencies, inflation radius. Write them down.
2. **Look first.** In RViz2 identify: the walls from the **static layer** in the global costmap; the **inflated gradient** around the walls; the robot footprint. Measure roughly how far the gradient extends from a wall (expected about 0.55 m).
3. **Prediction.** If you place a 0.3 m box 1.5 m in front of the robot, where will it appear, which costmaps will show it, and what shape will it have? (Expected: in both costmaps at the box's position, as obstacle cells on the faces the LiDAR sees, with an inflated gradient around them; in the local costmap first, since it updates faster.)
4. **Terminal 5:** spawn the box in the west room (the same command as Module 3, in Gazebo world coordinates):

   ```bash
   ros2 run gazebo_ros spawn_entity.py -entity block -file $(ros2 pkg prefix amr_sim)/share/amr_sim/models/obstacle_box/model.sdf -x -1.5 -y 1.45 -z 0.15
   ```

   In the map frame this is at about `(1.5, 0.95)`.
5. Watch RViz2 for a few seconds. Note when the obstacle appears in the local costmap and in the global costmap, and its shape.
6. **Terminal 4:** run `costmap_summary.py` on both costmaps; note the lethal and inflated counts. Compare with a run taken before the box was spawned.
7. **Terminal 5:** remove the box:

   ```bash
   ros2 service call /delete_entity gazebo_msgs/srv/DeleteEntity "{name: 'block'}"
   ```

   Watch the obstacle disappear (the beams now pass through, so the obstacle layer clears the cells). If a cell stays occupied, call the clearing service for that costmap.
8. **Gap prediction.** Using the cost table in section 6, predict which of the three lab gaps the global costmap shows as passable. Look at the doorway, the corridor and the gap beside `pillar_2` in the global costmap; note the colours.

**Expected observations and verification (illustrative).** The box appears as a small cluster of obstacle cells on the side facing the robot, surrounded by a gradient about 0.55 m wide, first in the local costmap. After removal the cells clear. In the global costmap the doorway and the corridor look passable but not free, and the gap beside `pillar_2` is almost closed.

> **No result is claimed here.** The author has not run Nav2 or Gazebo; the observations are expectations.

---

## 11. Diagnosing common costmap problems

| Symptom | Likely cause | What to check |
|---|---|---|
| an obstacle is **missing** from the costmap | outside `obstacle_max_range`; the scan topic or frame is wrong; `marking` is off; no transform from `lidar_link` | `ros2 topic hz /scan`; `tf2_echo base_link lidar_link`; the obstacle-layer settings |
| **excessive inflation**: the planner finds no route through a doorway | `robot_radius`, `inflation_radius` or `cost_scaling_factor` too large | `ros2 param get`; compare `2 × robot_radius` with the gap |
| **incorrect frames**: obstacles appear in the wrong place or not at all | `global_frame` or `robot_base_frame` wrong; the scan transform missing | the frame parameters; `view_frames` |
| **stale observations**: an obstacle stays after it has gone | clearing disabled, or the beams no longer pass through the cell | `clearing: True`; the clearing services |
| **unexpected occupied regions** | the map and the scan disagree (a localisation error); phantom obstacles from a wrong robot pose | RViz2: does the scan lie on the map walls? Re-check localisation |
| the costmap does not update at all | simulated time mismatch; the node is not active | `use_sim_time`; `ros2 lifecycle get` |
| a gap that should be passable is closed | the robot radius is larger than needed | compare the radius with the body (circumscribed radius 0.244 m) |

## 12. Common mistakes

- Treating the costmap as the map: it contains the map plus observations plus margins and changes while navigating.
- Using the default `robot_radius` of another robot.
- Expecting the LiDAR to mark a whole box; it marks only the faces it sees.
- Forgetting that the local costmap is small: obstacles beyond the window are invisible to the controller.
- Making the inflation larger "to be safe" and then wondering why the doorway is closed.
- Changing costmap parameters without restarting Nav2 and then assuming they were applied.

## 13. Recap

- A **costmap** says how costly each place is for the robot; it combines the saved map, current sensor observations and a safety margin.
- The **global costmap** (map frame, whole map, slow) serves the planner; the **local costmap** (odom frame, rolling window, fast) serves the controller.
- Layers: static, obstacle (LiDAR marking and clearing) and inflation; costs run from free through a gradient to inscribed (253) and lethal (254).
- The robot radius or footprint and the inflation settings decide which gaps are passable; for the `scout`, `robot_radius` 0.25 covers its 0.244 m corner distance.
- Resolution, size, update rate and frames shape how quickly and how precisely the costmap reflects the world.
- Diagnose problems by checking the scan, the transforms, the frames and the radius, and compare the costmaps with the scan and the map in RViz2.

## 14. Knowledge check

1. Give three differences between the saved map and a costmap.
2. Which costmap does the planner use, and which does the controller use? In which frames?
3. What do *marking* and *clearing* mean for a LiDAR beam?
4. What does the inflation layer do, and which two parameters control it?
5. Why can a doorway disappear from the costmap even though it is open in the map?
6. A box that was removed from the lab is still shown in the costmap. What do you check?

**Answers.** (1) the map is static and saved while the costmap is continuous and live; the costmap includes sensor observations and a safety margin; the costmap has a range of costs and accounts for the robot's size; (2) the planner uses the global costmap (frame `map`); the controller uses the local costmap (frame `odom`); (3) marking sets the cell where the beam ends as an obstacle, clearing clears the cells the beam passed through; (4) it adds a cost gradient around obstacles; `inflation_radius` and `cost_scaling_factor`; (5) the inflated obstacle zones of the two sides overlap because the robot radius or inflation is too large for the gap (the gap is narrower than `2 × robot_radius`); (6) whether clearing is enabled and the beams pass through that cell, and, if not, call the clearing service.

---

## References

- ROS2 Humble documentation: https://docs.ros.org/en/humble/
- Nav2 documentation: https://docs.nav2.org/
- Nav2 getting started: https://docs.nav2.org/getting_started/index.html
- Nav2 configuration guide: https://docs.nav2.org/configuration/index.html
- Nav2 concepts: https://docs.nav2.org/concepts/index.html
- Nav2 repository: https://github.com/ros-navigation/navigation2
- REP 105 (coordinate frames for mobile platforms): https://www.ros.org/reps/rep-0105.html
- Nav2 costmap 2D configuration: https://docs.nav2.org/configuration/packages/configuring-costmaps.html
- Nav2 costmap plugins (inflation, obstacle, static): https://docs.nav2.org/configuration/packages/costmap-plugins/inflation.html

> The links above were not re-checked by the author while preparing this material. Confirm them before publishing.

