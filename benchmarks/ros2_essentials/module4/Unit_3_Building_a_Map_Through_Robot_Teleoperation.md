# Building a Map Through Robot Teleoperation

## Learning objectives

After working through this reading you will be able to:

- prepare the simulated robot and SLAM Toolbox for mapping;
- explain the role of **keyboard teleoperation** in generating a map;
- verify the robot's **velocity command topic** and its **message type**;
- start SLAM Toolbox and the teleoperation interface together;
- plan and carry out a simple, safe exploration path that covers boundaries, corridors and open areas;
- explain how robot movement and LiDAR observations contribute to the map;
- monitor `/scan`, `/map`, `/tf` and odometry while mapping, and observe the map growing;
- avoid excessive speed, abrupt movement, repeated paths and incomplete coverage;
- recognise and fix common problems: a stationary map, the wrong teleoperation topic, missing scan data and unstable mapping.

## Prerequisites and assumptions

- **Ubuntu 22.04 LTS** with **ROS2 Humble** (Desktop).
- **The Module 3 simulation.** The simulator is **Gazebo Classic 11**, the robot is the **`scout`** differential-drive robot, and the code is the **`amr_sim`** package built in the Module 3 materials (workspace `/home/nxtwave/robot_ws/amr_ws` there; use your own path if it differs). In every terminal:

  ```bash
  source /opt/ros/humble/setup.bash
  source /usr/share/gazebo/setup.sh
  source ~/robot_ws/amr_ws/install/setup.bash        # your workspace's install folder
  ```

- **Starting the simulation (Terminal 1).** `ros2 launch amr_sim bringup.launch.py` starts Gazebo with the lab world (`lab_empty.world`), `robot_state_publisher`, and spawns the `scout` at x = −3.0 m, y = 0.5 m, facing +x. (`ros2 launch amr_sim whole_system.launch.py` starts the same system plus the `command_guard` safety layer used in Unit 3. Use one of the two, not both.)
- **What the Module 3 materials say this simulation provides:**

  | Item | Name | Details (as documented in Module 3) |
  |---|---|---|
  | LiDAR scan | `/scan` (`sensor_msgs/msg/LaserScan`) | 10 Hz, 360 beams from −π to +π, valid range 0.12 to 8.0 m, Gaussian noise (σ = 0.01 m), frame `lidar_link` |
  | Odometry | `/odom` (`nav_msgs/msg/Odometry`) | about 50 Hz, integrated from the wheel motion (so it **drifts**), starts at zero at the spawn pose |
  | Odometry transform | `odom → base_link` | published by the `scout_diff_drive` Gazebo plugin |
  | Robot transforms | `base_link → lidar_link` (static), wheels, IMU, camera | published by `robot_state_publisher` |
  | Map frame | `map` | **not published** until a SLAM or localisation node runs |
  | Velocity commands | `/cmd_vel` (`geometry_msgs/msg/Twist`) | read by `scout_diff_drive` |
  | True pose | `/ground_truth` (`nav_msgs/msg/Odometry`) | the simulator's true pose in the Gazebo world frame; for **checking only**, a real robot has no such topic |
  | Clock | `/clock` | simulated time: ROS2 nodes started by hand need `use_sim_time:=true` |

- **The base frame is `base_link`** (the robot has no `base_footprint`) and the LiDAR frame is `lidar_link`.
- The lab is the 8 m × 6 m room of Module 3 (outer walls, a dividing wall with a 0.9 m doorway, a corridor in the south-east corner, two pillars, a barrel and a crate; layout in Unit 3).
- These names come from the Module 3 reading materials. The author of this module has **not run** the simulation, ROS2, SLAM Toolbox or Nav2, and could not consult online documentation, so **confirm every name on your system** with the checks shown in each unit. All terminal outputs are **examples**, and map-related outputs are not real results.

Specific to this unit:

- The setup from the previous unit works: your notes list the scan topic, odometry topic and frame names, and SLAM Toolbox launches with your parameter file (`~/slam_config/slam_params.yaml` in the examples, with `base_frame: base_link`).
- The `scout` accepts velocity commands on `/cmd_vel` (Module 3). The course's own keyboard teleoperation program is **`keyboard_drive`**, in the `amr_sim` package; the standard `teleop_twist_keyboard` is an optional alternative (`sudo apt install ros-humble-teleop-twist-keyboard`).
- Terminal plan used from now on: **Terminal 1** simulation, **Terminal 2** checks and monitoring, **Terminal 3** SLAM Toolbox, **Terminal 4** RViz2, **Terminal 5** teleoperation.

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, file names and thresholds are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

Speeds, distances and the exploration route below are **teaching examples**. Adapt them to your robot's size and your world.

---

## 1. Introduction and motivation

SLAM Toolbox builds a map only from what the robot **sees**, and it can only see places the robot **goes**. Setting up the software (previous unit) therefore gives an empty map; the map appears as someone drives the robot around. In this module the driver is **you**, using the keyboard. This unit shows how to drive in a way that gives SLAM Toolbox good data, and how to recognise and fix the usual problems.

## 2. How movement and scans build the map

Each time the robot has moved far enough, SLAM Toolbox processes a new scan: it matches the scan to the existing map to correct the pose estimate, then adds the scan to the map (see the first unit). Several consequences follow:

- **No movement, no new map.** If the robot stays still, nothing new is seen. SLAM Toolbox also waits until the robot has moved a minimum distance or turned a minimum angle (the parameters `minimum_travel_distance` and `minimum_travel_heading`) before it processes another scan, so very small movements do not change the map.
- **Smooth movement helps.** Consecutive scans must overlap enough to be matched. Slow, steady motion gives similar successive scans; fast or jerky motion does not.
- **Coverage defines the map.** Cells never observed stay unknown. A corridor you did not drive down is missing from the map.
- **Revisiting helps.** Returning to a place you have already mapped lets SLAM Toolbox correct accumulated drift (loop closure).

## 3. Teleoperation: the velocity command topic

Mobile robots in ROS2 are usually driven by **velocity commands**: a message of type `geometry_msgs/msg/Twist` with a linear velocity (forward, in m/s, `linear.x`) and an angular velocity (turning, in rad/s, `angular.z`). The topic is often `/cmd_vel`, **but it is not always**. Do not assume; check.

```bash
# Terminal 2
ros2 topic list -t | grep -i -E "Twist|cmd_vel"
ros2 topic info /cmd_vel -v
ros2 interface show geometry_msgs/msg/Twist
```

- `ros2 topic list -t` shows topics with their types; a command topic has type `geometry_msgs/msg/Twist`.
- `ros2 topic info /cmd_vel -v` lists the publishers and subscribers. It should show **at least one subscriber**: the robot's driver. If the subscriber count is 0, nothing listens to your commands.

**In the Module 3 simulation** the command topic is `/cmd_vel` and its subscriber is the `scout_diff_drive` Gazebo plugin (the plugin always uses the topic names `cmd_vel` and `odom`).

**If you started the safety layer** (`ros2 launch amr_sim whole_system.launch.py`), the setup is different: commanders publish to **`/cmd_vel_in`**, the `command_guard` node limits the speed (at most 0.5 m/s and 1.5 rad/s) and stops the robot when commands stop arriving for 0.5 s, and only the guard publishes `/cmd_vel`. In that case `ros2 topic info /cmd_vel_in -v` shows `command_guard` as the subscriber, and the teleoperation tool must be pointed at `cmd_vel_in` (below).

Write down the real topic name and message type before you drive.

### The course's keyboard teleoperation program

```bash
# Terminal 5 (a real terminal window; the program reads single key presses)
ros2 run amr_sim keyboard_drive
```

With the safety layer running, connect it to the guard's input topic by remapping:

```bash
ros2 run amr_sim keyboard_drive --ros-args -r cmd_vel:=cmd_vel_in
```

The program prints its key map. As documented in Module 3:

| Key | Action |
|---|---|
| `w` / `s` | forward / backward |
| `a` / `d` | turn left / right (in place) |
| `q` / `e` | forward-left / forward-right (an arc) |
| `x` or space | **stop** |
| `r` / `f` | faster / slower (both speeds change by 10 %) |
| Ctrl+C | stop the robot and quit |

The starting speeds are 0.20 m/s forward and 0.50 rad/s turning; the program never commands more than 0.5 m/s and 1.5 rad/s. Set the starting speeds with parameters if you want them lower:

```bash
ros2 run amr_sim keyboard_drive --ros-args -p linear_speed:=0.15 -p angular_speed:=0.4
```

The terminal must be in the foreground to receive key presses, and the program repeats the current command about ten times a second while the robot is moving.

**Optional alternative.** The standard package `teleop_twist_keyboard` can be used instead: `ros2 run teleop_twist_keyboard teleop_twist_keyboard` (add `--ros-args -r cmd_vel:=cmd_vel_in` when the guard runs). Its keys differ (`i`, `,`, `j`, `l`, `k` to stop, `q`/`z` to change speeds); check its on-screen help.

### Choosing safe speeds

The `keyboard_drive` defaults (0.2 m/s, 0.5 rad/s) are already slow and are a good starting point for mapping. Press `f` to go slower if the map smears; avoid `r` until the map looks stable. Slow, steady movement is always safer for mapping.

---

## 4. Planning an exploration path in the lab

The Module 3 lab is an 8 m × 6 m room. Plan before you drive. Positions below are in the **Gazebo world** frame (the frame of the Gazebo window and of `/ground_truth`); the **map** that SLAM Toolbox builds has its origin at the robot's starting pose, so a world position `(x, y)` appears in the map at about `(x + 3.0, y − 0.5)` when the robot starts from the default spawn (−3.0, 0.5) facing +x.

```text
 y = +3   +-----------------------------+-----------------------------+
          |                             |                    [] pillar_2
          |                             |   (north part of divider)   |
 y = 1.9  |                         ====+                             |
          |            doorway (gap 0.9 m, y = 1.0 ... 1.9)           |
 y = 1.0  |                         ====+                             |
          |    [] pillar_1              |                             |
          |  start >  (-3.0, 0.5)       |   (south part of divider)   |
          |        crate []             |        +--------------------+ y = -2.0
          |  ( ) barrel                 |        |   corridor wall    |
 y = -3   +-----------------------------+--------+--------------------+
         x=-4                          x=0                          x=4
        (schematic, not to scale)
```

| Feature (Module 3 layout) | World position | Map position (default spawn) |
|---|---|---|
| room interior | x −4 … 4, y −3 … 3 | x −1.0 … 7.0, y −3.5 … 2.5 |
| dividing wall | x = 0, solid except the doorway | x = 3.0 |
| doorway | y from 1.0 to 1.9 (0.9 m wide) | y from 0.5 to 1.4 |
| corridor (south-east) | wall at y = −2.0 for x from 1.0 to 4.0; corridor 0.95 m wide | wall at y = −2.5 for x from 4.0 to 7.0 |
| `pillar_1`, `pillar_2` | (−2.0, 0.0), (3.25, 2.0), 0.4 m square | (1.0, −0.5), (6.25, 1.5) |
| `barrel_1`, `crate_1` | (−3.0, −1.8) radius 0.25 m; (−1.2, −1.0) 0.3 m cube | (0.0, −2.3); (1.8, −1.5) |

(The map positions are **computed** from the Module 3 layout and the spawn pose; they are expectations, not measurements.) The robot is about 0.4 m wide, so the 0.9 m doorway leaves roughly 0.25 m on each side and the 0.95 m corridor a little less: approach both slowly and centred.

A systematic route:

1. **West room first.** Starting at the spawn point, follow the walls: north wall, the dividing wall, the south wall, the west wall, staying at least 0.5 m from walls and obstacles. Pass the barrel, crate and `pillar_1` on the open side. If a gap looks too tight, leave it; the LiDAR will still see the object from both sides.
2. **Doorway.** Approach the doorway at y ≈ 1.45 at right angles to the dividing wall, centred, at the slowest speed, and pass through.
3. **East room.** Follow the east room's walls and pass `pillar_2` on the room side. Drive into the south-east corridor from its open (west) end, go to the end, turn on the spot and come back out.
4. **Close the loop.** Return through the doorway and finish at the start, so that SLAM Toolbox can recognise a place it has already mapped.
5. **Check for gaps.** The LiDAR's range is 8 m, but the lab's diagonal is about 10 m, so far walls seen from a corner may be missing. Drive through the middle of each room as well, and look for unknown (grey) areas next to the free space.

**Things to avoid**

| Avoid | Why |
|---|---|
| high speed | scans differ too much for reliable matching |
| abrupt starts, stops and turns | the pose estimate jumps; maps can smear |
| repeating the same path many times without new views | adds no information and can add error |
| leaving areas unexplored (for example the corridor) | they remain unknown |
| long empty stretches at speed | few features to match; the robot seems to slide |
| spinning in place for long | odometry heading drifts |
| squeezing through gaps with only a few centimetres to spare | collisions disturb the odometry |

---

## 5. Set up the display and monitoring

Start the pieces in separate terminals, each sourced as in the prerequisites:

**Terminal 1 — the simulation:**

```bash
ros2 launch amr_sim bringup.launch.py
```

(or `ros2 launch amr_sim whole_system.launch.py` with the safety layer; see section 3).

**Terminal 3 — SLAM Toolbox:**

```bash
ros2 launch slam_toolbox online_async_launch.py slam_params_file:=$HOME/slam_config/slam_params.yaml use_sim_time:=true
```

**Terminal 4 — RViz2** with simulated time:

```bash
ros2 run rviz2 rviz2 --ros-args -p use_sim_time:=true
```

In RViz2: set the **Fixed Frame** to `map`; add a **Map** display on `/map` (Durability Policy: Transient Local if necessary); add a **LaserScan** display on `/scan`; add a **TF** display (Add → By display type → TF) to see the frames; add a **RobotModel** display (Description Topic `/robot_description`, Durability Policy Transient Local) to see the robot.

**Terminal 5 — teleoperation:**

```bash
ros2 run amr_sim keyboard_drive
```

**Terminal 2 — monitoring** (use when needed):

```bash
ros2 topic hz /scan
ros2 topic hz /map
ros2 run tf2_ros tf2_echo map base_link
ros2 topic echo /odom --once
ros2 run amr_sim odom_vs_truth --ros-args -p use_sim_time:=true
```

| What to monitor | What it tells you |
|---|---|
| `ros2 topic hz /scan` | the scan is arriving at a steady rate (about 10 Hz) |
| `ros2 topic hz /map` | the map is being republished (a slow, regular rate) |
| `tf2_echo map base_link` | the robot's pose in the map changes as the robot moves |
| `ros2 topic echo /odom --once` | odometry changes when the robot moves |
| `odom_vs_truth` | the Module 3 program that compares the distance and angle from `/odom` with the true values from `/ground_truth`: it shows **how much the odometry is drifting** while you map (simulation only; a real robot has no ground truth) |

## 5A. Code: one command for mapping, and a coverage monitor

Two additions make the mapping session easier: a launch file that starts the simulation, SLAM Toolbox and RViz2 together, and a small program that reports **how much of the lab has been mapped** while you drive.

### `launch/mapping.launch.py`

```python
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    launch_folder = os.path.join(get_package_share_directory('amr_sim'), 'launch')

    # 1. The Module 3 simulation: Gazebo, the lab, the robot
    simulation = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(launch_folder, 'bringup.launch.py')),
        launch_arguments={
            'gui': LaunchConfiguration('gui'),
            'verbose': LaunchConfiguration('verbose'),
        }.items(),
    )

    # 2. SLAM Toolbox and RViz2 with the mapping view
    slam = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(launch_folder, 'slam.launch.py')),
        launch_arguments={'rviz': LaunchConfiguration('rviz')}.items(),
    )

    return LaunchDescription([
        DeclareLaunchArgument('gui', default_value='true', description='false = no Gazebo window'),
        DeclareLaunchArgument('verbose', default_value='false', description='detailed Gazebo messages'),
        DeclareLaunchArgument('rviz', default_value='true', description='false = no RViz2'),
        simulation,
        slam,
    ])
```

What it does: it includes `bringup.launch.py` (Gazebo, the lab, the robot) and the `slam.launch.py` of the previous unit. It deliberately does **not** start `command_guard`, so `keyboard_drive` publishes straight to `/cmd_vel`. SLAM Toolbox is started at once; it waits for the scans and transforms to appear.

### `amr_sim/map_stats.py` and `amr_sim/map_progress.py`

`map_stats.py` summarises one map message (and provides the counting function); `map_progress.py` reports every time the map is updated:

```python
import rclpy
from nav_msgs.msg import OccupancyGrid
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy


def summarise_grid(data, resolution):
    """Counts and areas for an occupancy grid given as a flat list of cell values."""
    unknown = sum(1 for v in data if v == -1)
    free = sum(1 for v in data if v == 0)
    occupied = sum(1 for v in data if v == 100)
    other = len(data) - unknown - free - occupied
    cell_area = resolution * resolution
    return {'unknown': unknown, 'free': free, 'occupied': occupied, 'other': other,
            'free_area': free * cell_area, 'known_area': (free + occupied + other) * cell_area}


class MapStats(Node):
    """Print basic facts about the first /map message received, then stop."""

    def __init__(self):
        super().__init__('map_stats')
        self.declare_parameter('topic', 'map')
        self.declare_parameter('transient_local', True)     # map publishers use this durability
        durability = (DurabilityPolicy.TRANSIENT_LOCAL if self.get_parameter('transient_local').value
                      else DurabilityPolicy.VOLATILE)
        qos = QoSProfile(depth=1, durability=durability, reliability=ReliabilityPolicy.RELIABLE)
        self.done = False
        self.create_subscription(OccupancyGrid, self.get_parameter('topic').value, self.on_map, qos)

    def on_map(self, msg):
        info = msg.info
        s = summarise_grid(msg.data, info.resolution)
        print(f'frame_id   : {msg.header.frame_id}')
        print(f'size       : {info.width} x {info.height} cells at {info.resolution} m/cell')
        print(f'origin     : ({info.origin.position.x}, {info.origin.position.y})')
        print(f'cells      : unknown={s["unknown"]} free={s["free"]} occupied={s["occupied"]} other={s["other"]}')
        print(f'areas      : free {s["free_area"]:.1f} m2, known {s["known_area"]:.1f} m2')
        self.done = True


def main(args=None):
    rclpy.init(args=args)
    node = MapStats()
    while rclpy.ok() and not node.done:
        rclpy.spin_once(node, timeout_sec=0.5)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
```

```python
import rclpy
from nav_msgs.msg import OccupancyGrid
from rclpy.node import Node
from rclpy.qos import QoSProfile

from amr_sim.map_stats import summarise_grid


class MapProgress(Node):
    """Report how much of the lab has been mapped every time /map is updated."""

    def __init__(self):
        super().__init__('map_progress')
        self.declare_parameter('topic', 'map')
        self.declare_parameter('expected_free_area', 47.4)   # Module 3 lab: 8 m x 6 m minus the obstacles
        self.first = None
        self.last = None
        # A volatile subscriber also receives a map that is re-published regularly
        self.create_subscription(OccupancyGrid, self.get_parameter('topic').value,
                                 self.on_map, QoSProfile(depth=1))

    def on_map(self, msg):
        s = summarise_grid(msg.data, msg.info.resolution)
        expected = self.get_parameter('expected_free_area').value
        share = 100.0 * s['free_area'] / expected if expected > 0 else 0.0
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9
        if self.first is None:
            self.first = (stamp, s['free_area'])
        self.last = (stamp, s['free_area'])
        self.get_logger().info(
            f'free {s["free_area"]:5.1f} m2 ({share:5.1f} % of {expected} m2), '
            f'known {s["known_area"]:5.1f} m2, grid {msg.info.width}x{msg.info.height}')


def main(args=None):
    rclpy.init(args=args)
    node = MapProgress()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    if node.first and node.last:
        print(f'\nFree area grew from {node.first[1]:.1f} m2 to {node.last[1]:.1f} m2 '
              f'in {node.last[0] - node.first[0]:.0f} s of simulated time.')
    node.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
```

What `map_progress.py` does: it subscribes to `/map`, counts the free, occupied and unknown cells each time the map is published, converts the free cells to an **area in square metres** (cells × resolution²) and compares it with `expected_free_area`. The default, 47.4 m², is the 8 m × 6 m lab interior (48 m²) minus the footprints of the pillars, the barrel and the crate; it is a computed approximation, so a finished map reaching 90 % or more of it is a good sign, not an exact score. On Ctrl+C it prints how the free area grew.

### Register the programs

Add to the `entry_points` of `setup.py`:

```python
            'map_stats = amr_sim.map_stats:main',
            'map_progress = amr_sim.map_progress:main',
```

### Run the whole mapping session

```bash
# Terminal 1: simulation + SLAM Toolbox + RViz2 (after: colcon build --packages-select amr_sim; source install/setup.bash)
ros2 launch amr_sim mapping.launch.py

# Terminal 2: drive (the route of section 4)
ros2 run amr_sim keyboard_drive

# Terminal 3: watch the coverage grow
ros2 run amr_sim map_progress --ros-args -p use_sim_time:=true
```

**Expected observations (illustrative).** `map_progress` prints a line for every map update, for example `free   3.1 m2 (  6.5 % of 47.4 m2), known 12.4 m2, grid 150x110`, with the free area increasing as you explore the west room, the doorway, the east room and the corridor. If the numbers stop growing while the map in RViz2 still has unknown regions, drive to those regions. **The numbers above are an illustration of the format, not a result.**

> **Code status.** The Python files were syntax-checked, and their logic (argument parsing, file loading, calculations) was tested on a computer with the ROS2 libraries replaced by stand-ins. They were **not run with ROS2, Gazebo or Nav2**: expect to debug on the first real run.

> **Code status.** The launch file was executed once against stand-in launch modules to catch Python mistakes (wrong names, missing imports). It was **not launched with ROS2**; argument names of the files it includes (for example `slam_params_file`, `map`, `params_file`) must be confirmed with `ros2 launch <package> <file> --show-args`.

---

## 6. Step-by-step practical activity: map the lab

**Purpose.** Create a 2D occupancy-grid map of the Module 3 lab by driving the `scout` with the keyboard.

**Prerequisites.** The Module 3 environment; the previous unit's checks pass; `~/slam_config/slam_params.yaml` edited for the robot.

**Steps**

1. **Terminal 1:** start the simulation (`ros2 launch amr_sim bringup.launch.py`). Wait for the robot to appear at the spawn point.
2. **Terminal 2:** find the command topic (section 3): `ros2 topic info /cmd_vel -v` shows the subscriber `scout_diff_drive`. Write down the name and type.
3. **Terminal 3:** start SLAM Toolbox. **Terminal 4:** start RViz2 and set it up (section 5).
4. **Prediction:** before moving, say what you expect to see in RViz2 when the robot drives forward 1 m. (Expected: the map around the robot grows in the direction of travel; the scan lines stay on the walls.)
5. **Terminal 5:** start `ros2 run amr_sim keyboard_drive`. Drive forward a short distance (`w`), then stop (`x`).
6. Check that the robot moved, the scan lines are on the walls and the map grew.
7. Follow the exploration plan of section 4: west room, doorway, east room and corridor, back through the doorway to the start.
8. During the drive, glance at the monitoring commands (section 5): the scan rate, the map updates and `odom_vs_truth`.
9. When the map looks complete, stop the robot (`x`). **Leave SLAM Toolbox and the simulation running**; the next unit saves this map from the live `/map` topic.
10. Write down: how long it took, any places that look wrong, any places still unknown, and the drift reported by `odom_vs_truth`.

**Expected observations (illustrative).** The map starts as a small patch around the robot and grows as the robot moves. Walls appear as thin dark lines, free space as light areas and unexplored space as grey. If everything works, the map should show a rectangle of about 8 m × 6 m with the dividing wall, the doorway, the corridor and the obstacles as small marks (the pillars about 0.4 m across, so about 8 cells at 5 cm resolution). When you return to the start, the outline closes without an obvious double wall. Small imperfections are normal.

**How to verify success**

- The robot moves in response to the keys.
- `/map` is published repeatedly and the map in RViz2 grows.
- The scan lines match the walls of the map.
- The outline of the explored area is closed, with no large unexplained gaps or duplicated walls.
- The size of the map matches the lab: about 8 m × 6 m.

> **No result is claimed here.** This reading describes what a successful run looks like; the author has not run the simulation or produced a map, and no screenshot is included.

---

## 7. Troubleshooting

| Symptom | Likely cause | Remedy |
|---|---|---|
| **the map does not change** and the robot does not move | wrong command topic, or the robot does not subscribe to it | `ros2 topic info <cmd_topic>` must show a subscriber; remap the tool to the correct topic |
| the robot moves but **the map does not grow** | SLAM Toolbox is not receiving scans, or minimum travel thresholds are not reached | check `ros2 topic hz <scan_topic>`; check `scan_topic`; move farther or turn more |
| `ros2 topic hz /scan` prints nothing | no scan data | check the simulator and the LiDAR; see the previous unit |
| teleoperation tool does nothing when keys are pressed | the terminal is not focused | click the teleoperation terminal |
| the robot drives but **the map smears or spins** | speed too high, abrupt turns, or timing/transform problems | slow down; check `use_sim_time`; check the transform chain |
| the map shows **duplicated walls** | odometry drift not corrected, or movement too fast | slow down; revisit places; the quality unit covers diagnosis |
| the robot cannot reach a corner | collision with obstacles | back up with `,` and approach more gently |
| RViz2 shows no map | wrong Fixed Frame or QoS | Fixed Frame `map`; Map display Durability Policy Transient Local |
| the map keeps jumping | two nodes publishing `map → odom`, or inconsistent time | stop duplicates (including the temporary identity `map → odom` of Module 3); check `use_sim_time` |
| the robot does not move although `keyboard_drive` runs | the safety layer is running and the program publishes `cmd_vel` while the guard listens to `cmd_vel_in` | start it with `--ros-args -r cmd_vel:=cmd_vel_in` |
| `keyboard_drive` stops at once with a message about the terminal | it was not started in a real terminal window | run it in a normal terminal |
| after `ros2 service call /reset_world std_srvs/srv/Empty` the map looks wrong | the world and the robot were reset but SLAM Toolbox still holds the old map | restart SLAM Toolbox after resetting the world |
| the robot is stuck against an obstacle | a collision | back up with `s` and approach more gently |

## 8. Common mistakes

- Using `/cmd_vel` without checking the robot's actual command topic (and forgetting `cmd_vel_in` when the safety layer runs).
- Driving at the teleoperation tool's default speed without checking it is slow enough.
- Stopping the SLAM Toolbox node before saving the map.
- Mapping only the middle of the room and not the boundary.
- Ignoring unknown (grey) regions next to free space.
- Repeating the same loop many times instead of covering new areas.

## 9. Recap

- The map grows only where the robot goes and sees; slow, steady, complete coverage gives the best result.
- Verify the **command topic and message type** (`geometry_msgs/msg/Twist`) before teleoperating, and remap the tool when the topic is not `cmd_vel`.
- Plan the route: boundary, interior, corridors, return to the start.
- Monitor `/scan`, `/map`, TF and odometry while mapping.
- Keep SLAM Toolbox running after the map is complete, so that the next step can save it.

## 10. Knowledge check

1. Why must you check the velocity command topic rather than assume `/cmd_vel`?
2. What does a subscriber count of 0 on the command topic tell you?
3. Give three reasons to drive slowly while mapping.
4. Why should the route end at the starting point?
5. The robot moves but the map never grows. What do you check?
6. Why must SLAM Toolbox keep running until the map is saved?

**Answers.** (1) robots use different topic names and some use other message types; (2) nothing is listening, so the robot will not move; (3) successive scans overlap and match better, odometry drift is smaller, and abrupt motion does not smear the map; (4) so that SLAM Toolbox can recognise a place it has already mapped and correct accumulated error; (5) the scan topic and its rate, the `scan_topic` parameter, the travel thresholds, and the transform chain; (6) the saving tool reads the live `/map` topic that SLAM Toolbox publishes.

---

## References

- ROS2 Humble documentation: https://docs.ros.org/en/humble/
- SLAM Toolbox repository (README, parameters, launch files): https://github.com/SteveMacenski/slam_toolbox
- Nav2 documentation: https://docs.nav2.org/
- Nav2 map server: https://docs.nav2.org/configuration/packages/configuring-map-server.html
- Nav2 AMCL: https://docs.nav2.org/configuration/packages/configuring-amcl.html
- `teleop_twist_keyboard` package: https://docs.ros.org/en/humble/p/teleop_twist_keyboard/
- REP 105 (coordinate frames for mobile platforms): https://www.ros.org/reps/rep-0105.html

> The links above were not re-checked by the author while preparing this material. Confirm them before publishing.

