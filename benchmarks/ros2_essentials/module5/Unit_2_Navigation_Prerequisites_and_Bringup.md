# Navigation Prerequisites and Nav2 Bringup

## Learning objectives

After working through this reading you will be able to:

- list the prerequisites for autonomous navigation and verify them;
- verify that a **saved map** is available and that the robot is **localised**;
- explain the roles of the `map`, `odom`, `base_link` and sensor frames and check the TF relationships;
- check the LiDAR scan and odometry topics and identify the robot's **velocity command interface**;
- install or verify the Nav2 packages for ROS2 Humble;
- explain the purpose of a Nav2 bringup launch file and launch Nav2 with an existing map and a compatible robot configuration;
- explain **lifecycle-managed** navigation nodes, and verify that the navigation stack has started correctly;
- recognise and fix common start-up errors: missing transforms, unavailable maps, missing sensor data, wrong topic names and inactive lifecycle nodes.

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

- The saved map exists (`~/maps/lab/lab_v1.yaml` and `lab_v1.pgm`).
- **Stop anything left over from the SLAM module**: SLAM Toolbox, a separate map server, a separate AMCL and the temporary identity `map → odom` publisher must **not** be running. The Nav2 bringup in this unit starts its own map server and AMCL.
- The Module 4 parameter file copy exists: `~/nav2_config/localization_params.yaml`. This unit extends it into a full Nav2 parameter file.

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, goal positions and file names are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

---

## 1. Introduction and motivation

Nav2 is a set of nodes that depend on each other and on the robot. Starting it successfully is mostly a matter of **checking that the inputs it needs exist, with the names it expects**, and then telling Nav2 the real names through a parameter file. Almost every start-up failure in practice is one of: a transform that does not exist, a map that did not load, a sensor topic with a different name, or a node that never became active. This unit works through the checks first, then starts Nav2, then verifies that it is really ready.

## 2. The prerequisite checklist

| # | Prerequisite | How you verify it |
|---|---|---|
| 1 | a saved map (`.yaml` and `.pgm`) | `ls`, `cat` (section 3) |
| 2 | the robot's LiDAR scan | `ros2 topic hz /scan` (section 5) |
| 3 | odometry and the transform `odom → base_link` | `ros2 topic hz /odom`, `tf2_echo odom base_link` |
| 4 | the transform from the base to the LiDAR | `tf2_echo base_link lidar_link` |
| 5 | a velocity command interface | `ros2 topic info /cmd_vel -v` |
| 6 | localisation providing `map → odom` | after bringup: `tf2_echo map odom` |
| 7 | simulated time used consistently | `ros2 topic echo /clock --once`; `use_sim_time:=true` |
| 8 | Nav2 packages installed | `ros2 pkg list`, looking for `nav2_*` packages |
| 9 | a Nav2 parameter file that matches the robot | section 8 |

Items 1 to 5 and 7 to 8 can be checked **before** Nav2 starts; item 6 is checked after the localisation starts.

## 3. Verify the saved map

```bash
ls -l ~/maps/lab/
cat ~/maps/lab/lab_v1.yaml
python3 check_map.py ~/maps/lab/lab_v1.yaml
```

- Both `lab_v1.yaml` and `lab_v1.pgm` must exist, and the YAML's `image:` line must name the image next to it.
- `check_map.py` is the small script from the SLAM module; it prints the map size in metres. For the Module 3 lab you expect about 8 m × 6 m of explored area.
- Note the `resolution` (for example 0.05 m) and the `origin`.

Because the map was built from the default spawn, **the map frame's origin is the robot's spawn pose**. For the lab, a Gazebo world position `(x, y)` is at about `(x + 3.0, y − 0.5)` in the map (a computed relation, from the Module 3 spawn).

## 4. The frames and their roles

| Frame | Role | Published by |
|---|---|---|
| `map` | the fixed world frame of the saved map; **goals are expressed in it** | the root of the tree |
| `odom` | the smooth, drifting odometry frame; the local costmap works in it | the robot's odometry |
| `base_link` | the robot body | the robot (the `odom → base_link` transform) |
| sensor frames (`lidar_link`) | where each sensor sits on the robot | `robot_state_publisher`, from the robot description |

The required chain is:

```text
map ──► odom ──► base_link ──► lidar_link
 ▲        ▲          ▲              ▲
AMCL   robot's    robot's   robot_state_publisher
       odometry   odometry
```

- `map → odom` is published by **AMCL** (localisation). Without it Nav2 cannot place the robot in the map; this is the most frequent start-up problem.
- The Module 3 robot has the base frame **`base_link`** and no `base_footprint`. Several Nav2 defaults assume `base_footprint` or `base_link`, so every entry that names the base frame must be checked.
- **Each transform has exactly one publisher.** A second publisher of `map → odom` (for example the temporary identity transform of Module 3 or SLAM Toolbox) corrupts the localisation.

## 5. Check the sensor and velocity interfaces

Start the simulation in **Terminal 1** (`ros2 launch amr_sim bringup.launch.py`) and run the checks in **Terminal 4**:

```bash
ros2 topic hz /scan
ros2 topic echo /scan --once --no-arr
ros2 topic hz /odom
ros2 topic echo /odom --once
ros2 run tf2_ros tf2_echo odom base_link
ros2 run tf2_ros tf2_echo base_link lidar_link
ros2 topic echo /clock --once
ros2 topic info /cmd_vel -v
ros2 interface show geometry_msgs/msg/Twist
```

What to look for (expectations from the Module 3 materials; not run by the author):

| Check | Expected |
|---|---|
| `/scan` | `sensor_msgs/msg/LaserScan`, about 10 Hz, `frame_id: lidar_link`, `range_max` 8.0 |
| `/odom` | `nav_msgs/msg/Odometry`, about 50 Hz, `frame_id: odom`, `child_frame_id: base_link` |
| `tf2_echo odom base_link` | a transform that changes when the robot moves |
| `tf2_echo base_link lidar_link` | about `[0.080, 0.000, 0.080]`, no rotation |
| `/clock` | messages (simulated time) |
| `/cmd_vel` | type `geometry_msgs/msg/Twist`, **one subscriber** (the robot's drive plugin) and no publisher yet |

### The velocity command interface

Nav2 sends velocity commands as `geometry_msgs/msg/Twist`. The robot reads `/cmd_vel` (Module 3). **Do not assume this for other robots**: check `ros2 topic info /cmd_vel -v` and adapt.

In the default Humble bringup the commands pass through two stages: the **controller server** publishes `cmd_vel_nav` and the **velocity smoother** republishes it, smoothed, on `/cmd_vel` (confirm on your system with `ros2 topic info /cmd_vel_nav -v` and `ros2 topic info /cmd_vel -v` after bringup). Two consequences:

- Nav2 must be the **only publisher of `/cmd_vel`**. Do not run `keyboard_drive` or any other commander while Nav2 is driving.
- This is why this module uses `bringup.launch.py` and **not** `whole_system.launch.py`: that launch file starts the Module 3 `command_guard`, which also publishes `/cmd_vel`. Routing Nav2's output through the guard would need Nav2's output topic remapped to `cmd_vel_in`, which is outside this module.

## 6. Install or verify Nav2

```bash
ros2 pkg list | grep nav2
sudo apt install ros-humble-navigation2 ros-humble-nav2-bringup
ros2 pkg prefix nav2_bringup
ls $(ros2 pkg prefix nav2_bringup)/share/nav2_bringup/launch
ls $(ros2 pkg prefix nav2_bringup)/share/nav2_bringup/params
ls $(ros2 pkg prefix nav2_bringup)/share/nav2_bringup/rviz
```

- The first command lists installed Nav2 packages (`nav2_bt_navigator`, `nav2_planner`, `nav2_controller`, `nav2_costmap_2d`, `nav2_amcl`, `nav2_map_server`, `nav2_waypoint_follower` and others); if the list is empty, install with `apt`.
- The `launch` folder typically contains `bringup_launch.py`, `localization_launch.py`, `navigation_launch.py`, `slam_launch.py` and `rviz_launch.py`. (A TurtleBot3-specific simulation launch file may also be present; this module does not use it.) **Use the names you actually see.**
- The `params` folder typically contains `nav2_params.yaml`, the default parameter file, and the `rviz` folder contains `nav2_default_view.rviz`.

## 7. The Nav2 bringup launch file

A **bringup launch file** starts, in the right order and with the right parameters, everything needed for navigation, so that you do not start a dozen nodes by hand. The main file is `bringup_launch.py` in `nav2_bringup`. Without SLAM it starts:

```text
bringup_launch.py
├── localisation:  map_server  +  amcl  +  lifecycle_manager_localization
└── navigation:    controller_server, smoother_server, planner_server, behavior_server,
                   bt_navigator, waypoint_follower, velocity_smoother
                   + lifecycle_manager_navigation
```

List its arguments on your system:

```bash
ros2 launch nav2_bringup bringup_launch.py --show-args
```

The ones used here (the names are expected; confirm with the command above):

| Argument | Meaning | Value used |
|---|---|---|
| `map` | full path of the map's YAML file | `$HOME/maps/lab/lab_v1.yaml` |
| `params_file` | the Nav2 parameter file | `$HOME/nav2_config/nav2_params.yaml` |
| `use_sim_time` | follow the simulator's `/clock` | `true` |
| `autostart` | configure and activate the nodes automatically | `true` (the default) |
| `slam` | run SLAM instead of localisation (default false) | leave at its default |

**Two ways to start the same system.** Module 4 started localisation alone (`localization_launch.py`). You can either (A) use `bringup_launch.py`, which starts localisation **and** navigation; or (B) start `localization_launch.py` as in Module 4 and then `navigation_launch.py` for the navigation servers. Pick one and do not run localisation twice. This reading uses (A).

## 8. The parameter file

Nav2 reads all settings from one YAML file. Start from the Module 4 copy of the default file, which already contains every Nav2 section:

```bash
cp ~/nav2_config/localization_params.yaml ~/nav2_config/nav2_params.yaml
```

(If you do not have it, copy the default: `cp $(ros2 pkg prefix nav2_bringup)/share/nav2_bringup/params/nav2_params.yaml ~/nav2_config/nav2_params.yaml`.)

**Required edits for the Module 3 robot** (the defaults assume a different robot, so these entries must match):

| Entry | Set to | Why |
|---|---|---|
| `amcl` → `base_frame_id` | `"base_link"` | the robot's base frame |
| `amcl` → `scan_topic` | `scan` | the LiDAR topic |
| `bt_navigator` → `robot_base_frame` | `base_link` | the frame the robot pose is read from |
| `bt_navigator` → `odom_topic` | `/odom` | the odometry topic |
| `local_costmap` and `global_costmap` → `robot_base_frame` | `base_link` | the robot frame for the costmaps |
| both costmaps' obstacle layers → `scan` → `topic` | `/scan` | where the LiDAR data comes from |

**Illustrative edits** (sensible for this robot, but choices you may change):

| Entry | Example | Why |
|---|---|---|
| `amcl` → `laser_max_range` | `8.0` | the LiDAR's real maximum range |
| `amcl` → `set_initial_pose`, `initial_pose` | `true`; x 0.0, y 0.0, yaw 0.0 | starts AMCL at the map origin, which is the spawn pose (so no click in RViz2 is needed) |
| both costmaps → `robot_radius` | `0.25` | the smallest circle around the robot is 0.244 m (next unit explains this value) |

An excerpt of the entries above (the real file has many more, which you leave unchanged for now):

```yaml
amcl:
  ros__parameters:
    base_frame_id: "base_link"
    odom_frame_id: "odom"
    global_frame_id: "map"
    scan_topic: scan
    laser_max_range: 8.0
    set_initial_pose: true
    initial_pose:
      x: 0.0
      y: 0.0
      z: 0.0
      yaw: 0.0

bt_navigator:
  ros__parameters:
    global_frame: map
    robot_base_frame: base_link
    odom_topic: /odom

local_costmap:
  local_costmap:
    ros__parameters:
      global_frame: odom
      robot_base_frame: base_link
      robot_radius: 0.25

global_costmap:
  global_costmap:
    ros__parameters:
      global_frame: map
      robot_base_frame: base_link
      robot_radius: 0.25
```

The default values in the shipped file belong to another robot (typically a small TurtleBot-like robot): for example a smaller `robot_radius` and speed limits for that robot. Keep the other defaults for now. `use_sim_time` is also set in every section of the file, but the launch argument `use_sim_time:=true` overrides it (the launch file rewrites it; confirm on your system).

## 8A. Code: generate the Nav2 parameter file

Section 8 listed the entries of the parameter file that must match the robot. Instead of editing the long shipped file by hand, use the tool from the SLAM module (`tools/make_nav2_params.py`, Unit 6 of Module 4, also in the code folder). It reads the Nav2 parameter file that is installed with `nav2_bringup`, changes only the robot-specific entries, and writes `config/nav2_params.yaml` inside your package (the default file is never touched):

```bash
cd ~/robot_ws/amr_ws/src/amr_sim
python3 tools/make_nav2_params.py                      # all edits: localisation and navigation
python3 tools/make_nav2_params.py --radius 0.25        # the same, with the robot radius spelled out
```

In full mode (without `--only localization`) it makes the edits of the first table of section 8, for the `scout`:

| Entry set | Value |
|---|---|
| `amcl.base_frame_id`, `scan_topic`, `laser_max_range` | `base_link`, `scan`, 8.0 |
| `amcl.set_initial_pose`, `initial_pose` | `true`; x 0.0, y 0.0, z 0.0, yaw 0.0 (the map origin) |
| `bt_navigator.robot_base_frame`, `odom_topic` | `base_link`, `/odom` |
| `local_costmap` and `global_costmap`: `robot_base_frame` | `base_link` |
| `local_costmap` and `global_costmap`: `robot_radius` | 0.25 (a `footprint` entry, if present, is removed because it would override the radius) |
| the scan topic of the local voxel layer and the global obstacle layer | `/scan` |
| `use_sim_time` | `true` wherever the file has the entry |

It prints every change (`set ...`, `ok ... (already correct)`, `removed ...`) and warns (`WARNING ... not found`) when an entry does not exist in your Nav2 version; edit those by hand. Read the printed list once: it is a compact review of what Nav2 needs to know about your robot. Open `config/nav2_params.yaml` afterwards to see the result. Run the tool again whenever you change the radius or frames; it always starts from the shipped file.

**What was tested.** The tool was run on a small mock of the default file (the same structure: `amcl`, `bt_navigator`, `local_costmap` and `global_costmap` sections): it made the edits above, removed the footprint, and in `--only localization` mode left the navigation entries alone. It was **not run on the real shipped file**.

---

## 9. Launch Nav2

**Terminal 1** — the simulation (leave it running):

```bash
ros2 launch amr_sim bringup.launch.py
```

**Terminal 2** — Nav2 (localisation and navigation):

```bash
ros2 launch nav2_bringup bringup_launch.py map:=$HOME/maps/lab/lab_v1.yaml params_file:=$HOME/nav2_config/nav2_params.yaml use_sim_time:=true autostart:=true
```

**Terminal 3** — RViz2 with the Nav2 view and simulated time:

```bash
ros2 run rviz2 rviz2 -d $(ros2 pkg prefix nav2_bringup)/share/nav2_bringup/rviz/nav2_default_view.rviz --ros-args -p use_sim_time:=true
```

(`rviz_launch.py` also exists, but RViz2 must use simulated time as well, as the Module 3 materials explain, so the direct command is used here.)

If you did **not** enable `set_initial_pose`, give the initial pose in RViz2 with the *2D Pose Estimate* tool (the robot is at the map origin facing +x if the simulation was started with the default spawn).

**Example of what the Nav2 terminal should show** (illustrative; wording differs between versions):

```text
[lifecycle_manager]: Starting managed nodes bringup...
[lifecycle_manager]: Configuring map_server ...
[lifecycle_manager]: Activating amcl ...
[lifecycle_manager_localization]: Managed nodes are active
...
[lifecycle_manager_navigation]: Managed nodes are active
```

## 10. Lifecycle nodes and readiness

Nav2's servers are lifecycle nodes (Unit 1). Each lifecycle manager brings its nodes up in order; if any node fails to configure or activate, the manager **aborts the bring-up** and the remaining nodes stay inactive. So "the launch file ran" does not mean "navigation is ready". Check the states:

```bash
ros2 lifecycle nodes
for n in map_server amcl controller_server smoother_server planner_server behavior_server bt_navigator waypoint_follower velocity_smoother; do echo -n "$n: "; ros2 lifecycle get /$n; done
```

Each node should report `active [3]`. (A node still `unconfigured [1]` or `inactive [2]` was not brought up; the Nav2 terminal explains why.)

## 11. Verify that the navigation stack has started correctly

| Check | Command | Expected |
|---|---|---|
| all nodes active | the loop above | `active [3]` for each |
| the Nav2 nodes exist | `ros2 node list` | `/bt_navigator`, `/controller_server`, `/planner_server`, `/behavior_server`, `/waypoint_follower`, `/map_server`, `/amcl`, lifecycle managers |
| the goal interface exists | `ros2 action list -t` | `/navigate_to_pose [nav2_msgs/action/NavigateToPose]` and others |
| the map is published | `ros2 topic info /map -v` | one publisher (`map_server`), transient local |
| the robot is localised | `ros2 run tf2_ros tf2_echo map base_link` | a transform that is close to `[0, 0, 0]` at the start |
| the chain is complete | `ros2 run tf2_tools view_frames` | `map → odom → base_link → ...` with one root |
| the velocity chain | `ros2 topic info /cmd_vel -v` | publisher `velocity_smoother`, subscriber the drive plugin |
| the costmaps exist | `ros2 topic list`, looking for `costmap` | `/global_costmap/costmap`, `/local_costmap/costmap` |

In RViz2 you should see the map, the robot, the laser scan on the map walls and the two costmaps (the default view includes them). If the scan does not lie on the map walls, the initial pose is wrong; fix it before sending any goal.

## 11A. Code: the navigation launch file and a readiness checker

### `launch/navigation.launch.py`

The Nav2 bringup of section 9, as a package launch file with sensible defaults:

```python
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    package_dir = get_package_share_directory('amr_sim')
    nav2_dir = get_package_share_directory('nav2_bringup')

    # Nav2's own bringup: localisation (map server + AMCL) and navigation (planner, controller,
    # costmaps, behaviour tree navigator, waypoint follower ...), all lifecycle-managed
    nav2 = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(nav2_dir, 'launch', 'bringup_launch.py')),
        launch_arguments={
            'map': LaunchConfiguration('map'),
            'params_file': LaunchConfiguration('params'),
            'use_sim_time': 'true',
            'autostart': 'true',
        }.items(),
    )

    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        arguments=['-d', os.path.join(package_dir, 'rviz', 'nav.rviz')],
        parameters=[{'use_sim_time': True}],
        condition=IfCondition(LaunchConfiguration('rviz')),
        output='screen',
    )

    return LaunchDescription([
        DeclareLaunchArgument('map',
                              default_value=os.path.join(package_dir, 'maps', 'lab_v1.yaml'),
                              description='Full path of the map YAML file'),
        DeclareLaunchArgument('params',
                              default_value=os.path.join(package_dir, 'config', 'nav2_params.yaml'),
                              description='Nav2 parameter file (made by tools/make_nav2_params.py)'),
        DeclareLaunchArgument('rviz', default_value='true', description='false = no RViz2'),
        nav2,
        rviz_node,
    ])
```

What it does: it includes Nav2's `bringup_launch.py` with the saved map installed in the package (`maps/lab_v1.yaml`), the parameter file generated in section 8A and `use_sim_time:=true`, and starts RViz2 with `rviz/nav.rviz` (the view from Module 4: map, both costmaps, scan, paths, footprint). Every default can be overridden:

```bash
# Terminal 1: the simulation
ros2 launch amr_sim bringup.launch.py
# Terminal 2: Nav2 + RViz2 (after: colcon build --packages-select amr_sim; source install/setup.bash)
ros2 launch amr_sim navigation.launch.py
ros2 launch amr_sim navigation.launch.py map:=$HOME/maps/lab/lab_v1.yaml rviz:=false      # variants
```

(Stop any `localization.launch.py` from Module 4 first: this launch file starts its own map server and AMCL.)

### `amr_sim/nav_check.py`: is everything ready?

Sections 5, 10 and 11 listed many checks. This program performs them in one go and prints `[ OK ]` or `[FAIL]` for each, in the spirit of the Module 3 monitors:

```python
import sys

import rclpy
from lifecycle_msgs.srv import GetState
from nav2_msgs.action import ComputePathToPose, FollowPath, FollowWaypoints, NavigateToPose
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from tf2_ros import Buffer, TransformListener

LIFECYCLE_NODES = ['map_server', 'amcl', 'controller_server', 'smoother_server', 'planner_server',
                   'behavior_server', 'bt_navigator', 'waypoint_follower', 'velocity_smoother']
ACTIONS = [('navigate_to_pose', NavigateToPose), ('compute_path_to_pose', ComputePathToPose),
           ('follow_path', FollowPath), ('follow_waypoints', FollowWaypoints)]
TRANSFORMS = {
    'sim': [('odom', 'base_link'), ('base_link', 'lidar_link')],
    'localisation': [('odom', 'base_link'), ('base_link', 'lidar_link'), ('map', 'odom'), ('map', 'base_link')],
    'nav': [('odom', 'base_link'), ('base_link', 'lidar_link'), ('map', 'odom'), ('map', 'base_link')],
}


def rate_ok(count, seconds, expected_hz):
    """True when the measured rate is at least half of the expected rate."""
    return seconds > 0 and (count / seconds) >= 0.5 * expected_hz


class NavCheck(Node):
    """Check what navigation needs. Stages: sim (robot only), localisation (+ map, AMCL), nav (everything)."""

    def __init__(self):
        super().__init__('nav_check')
        self.declare_parameter('stage', 'nav')
        self.declare_parameter('listen_s', 4.0)
        self.results = []
        self.scan_count = 0
        self.odom_count = 0
        self.map_count = 0
        self.scan_frame = ''
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self)
        self.create_subscription(LaserScan, 'scan', self.on_scan, qos_profile_sensor_data)
        self.create_subscription(Odometry, 'odom', self.on_odom, 10)
        map_qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                             reliability=ReliabilityPolicy.RELIABLE)
        self.create_subscription(OccupancyGrid, 'map', self.on_map, map_qos)

    def on_scan(self, msg):
        self.scan_count += 1
        self.scan_frame = msg.header.frame_id

    def on_odom(self, _msg):
        self.odom_count += 1

    def on_map(self, _msg):
        self.map_count += 1

    def record(self, ok, text):
        self.results.append(ok)
        print(('[ OK ] ' if ok else '[FAIL] ') + text)

    def listen(self, seconds):
        end = self.get_clock().now().nanoseconds + int(seconds * 1e9)
        while rclpy.ok() and self.get_clock().now().nanoseconds < end:
            rclpy.spin_once(self, timeout_sec=0.1)

    def check_streams(self, seconds, stage):
        self.record(rate_ok(self.scan_count, seconds, 10.0),
                    f'/scan: {self.scan_count / seconds:.1f} Hz, frame "{self.scan_frame}" (expected about 10 Hz, lidar_link)')
        self.record(rate_ok(self.odom_count, seconds, 50.0),
                    f'/odom: {self.odom_count / seconds:.1f} Hz (expected about 50 Hz)')
        if stage != 'sim':
            self.record(self.map_count > 0, f'/map: {self.map_count} message(s) received')

    def check_transforms(self, stage):
        for target, source in TRANSFORMS[stage]:
            ok = self.buffer.can_transform(target, source, Time())
            self.record(ok, f'transform {target} -> {source}')

    def check_velocity(self, stage):
        subs = [e.node_name for e in self.get_subscriptions_info_by_topic('/cmd_vel')]
        pubs = [e.node_name for e in self.get_publishers_info_by_topic('/cmd_vel')]
        self.record(len(subs) >= 1, f'/cmd_vel subscribers: {subs}')
        if stage == 'nav':
            self.record('velocity_smoother' in pubs, f'/cmd_vel publishers: {pubs} (expected velocity_smoother only)')
        else:
            self.record(len(pubs) == 0, f'/cmd_vel publishers: {pubs} (expected none yet)')

    def check_lifecycle(self, names):
        for name in names:
            client = self.create_client(GetState, f'/{name}/get_state')
            if not client.wait_for_service(timeout_sec=1.0):
                self.record(False, f'lifecycle {name}: service not available')
                continue
            future = client.call_async(GetState.Request())
            rclpy.spin_until_future_complete(self, future, timeout_sec=2.0)
            label = future.result().current_state.label if future.result() else 'no answer'
            self.record(label == 'active', f'lifecycle {name}: {label}')

    def check_actions(self):
        for name, action_type in ACTIONS:
            client = ActionClient(self, action_type, name)
            self.record(client.wait_for_server(timeout_sec=1.0), f'action server /{name}')


def main(args=None):
    rclpy.init(args=args)
    node = NavCheck()
    stage = node.get_parameter('stage').value
    if stage not in TRANSFORMS:
        print(f'error: stage must be one of {list(TRANSFORMS)}')
        sys.exit(2)
    seconds = node.get_parameter('listen_s').value
    print(f'Checking stage "{stage}" (listening for {seconds:.0f} s) ...')
    node.listen(seconds)
    node.check_streams(seconds, stage)
    node.check_transforms(stage)
    node.check_velocity(stage)
    if stage in ('localisation', 'nav'):
        node.check_lifecycle(['map_server', 'amcl'] if stage == 'localisation' else LIFECYCLE_NODES)
    if stage == 'nav':
        node.check_actions()
    failures = node.results.count(False)
    print(f'\n{len(node.results) - failures} checks passed, {failures} failed.')
    node.destroy_node()
    rclpy.shutdown()
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
```

Add to the `entry_points` of `setup.py`:

```python
            'nav_check = amr_sim.nav_check:main',
```

It has three **stages**, so it is useful at every step:

```bash
ros2 run amr_sim nav_check --ros-args -p use_sim_time:=true -p stage:=sim            # robot only: scan, odom, transforms, /cmd_vel
ros2 run amr_sim nav_check --ros-args -p use_sim_time:=true -p stage:=localisation   # + the map, map -> odom, map server, AMCL
ros2 run amr_sim nav_check --ros-args -p use_sim_time:=true -p stage:=nav            # + all Nav2 nodes and actions (default)
```

What it checks: the **rates and frames** of `/scan` and `/odom`; that **transforms** exist (`odom → base_link`, `base_link → lidar_link` and, from the localisation stage, `map → odom` and `map → base_link`); who **subscribes and publishes `/cmd_vel`** (the drive plugin must subscribe; in the `nav` stage only `velocity_smoother` should publish); the **lifecycle state** of each Nav2 node (it must be `active`); and that the **action servers** `navigate_to_pose`, `compute_path_to_pose`, `follow_path` and `follow_waypoints` exist. It exits with a non-zero code when a check fails, so a script can use it.

**Example of the output format** (illustrative; a made-up run of a healthy system, not a result):

```text
Checking stage "nav" (listening for 4 s) ...
[ OK ] /scan: 10.0 Hz, frame "lidar_link" (expected about 10 Hz, lidar_link)
[ OK ] /odom: 50.0 Hz (expected about 50 Hz)
[ OK ] /map: 1 message(s) received
[ OK ] transform odom -> base_link
[ OK ] transform base_link -> lidar_link
[ OK ] transform map -> odom
[ OK ] transform map -> base_link
[ OK ] /cmd_vel subscribers: ['scout_diff_drive']
[ OK ] /cmd_vel publishers: ['velocity_smoother'] (expected velocity_smoother only)
[ OK ] lifecycle map_server: active
...
[ OK ] action server /follow_waypoints

13 checks passed, 0 failed.
```

The `/cmd_vel` publisher check assumes the default Humble bringup (controller server, then velocity smoother); if your system differs, change that one line.

> **Code status.** The Python files were syntax-checked, and their logic (argument parsing, file loading, calculations) was tested on a computer with the ROS2 libraries replaced by stand-ins. They were **not run with ROS2, Gazebo or Nav2**: expect to debug on the first real run.

> **Code status.** The launch file was executed once against stand-in launch modules to catch Python mistakes (wrong names, missing imports). It was **not launched with ROS2**; argument names of the files it includes (for example `slam_params_file`, `map`, `params_file`) must be confirmed with `ros2 launch <package> <file> --show-args`.

---

## 12. Step-by-step practical activity: bring Nav2 up

**Purpose.** Verify the prerequisites, start Nav2 with the saved map, and prove that the stack is ready.

**Prerequisites.** Everything above; SLAM-module nodes stopped.

1. **Terminal 1:** start the simulation.
2. **Terminal 4:** verify the map (section 3) and the sensor and velocity interfaces (section 5). Write down the real names if they differ from the expected ones.
3. Check the Nav2 packages and list the launch files (section 6).
4. Prepare `~/nav2_config/nav2_params.yaml` and make the required edits (section 8).
5. **Terminal 2:** start Nav2 (section 9). Read the output until both lifecycle managers report that the managed nodes are active.
6. **Terminal 3:** start RViz2. If needed, give the initial pose.
7. **Terminal 4:** run the readiness checks (sections 10 and 11).
8. **Prediction:** what would you see in the RViz2 costmaps if the robot were localised in the wrong place? (Answer: the static obstacles of the costmap would not line up with the laser scan.)

**Expected observations and verification.** All lifecycle nodes are `active [3]`; the actions `/navigate_to_pose` and `/follow_waypoints` exist; `tf2_echo map base_link` works; RViz2 shows the map, the robot, a scan that lines up with the walls and both costmaps. **Do not send a goal yet**: the following units explain what the costmaps show and what a goal contains.

> **No result is claimed here.** The author has not run Nav2; the tables describe what a correctly working system is expected to show.

---

## 13. Troubleshooting start-up errors

| Symptom | Likely cause | Remedy |
|---|---|---|
| *Timed out waiting for transform from base_link to map* (the costmap node keeps waiting) | no `map → odom` transform: AMCL has no initial pose, or is not active | give the initial pose (or set `set_initial_pose: true`); check `ros2 lifecycle get /amcl` |
| the map server fails; no `/map` | wrong or missing `map:=` path, YAML error, or a missing image | use the full path; `cat` the YAML; check `image:` |
| *Failed to bring up all requested nodes* and nodes stay inactive | one node failed to configure (a parameter or a frame) | read the first error above that message; fix the parameter file |
| the costmaps are empty or never update | the scan topic name in the costmap obstacle layers is wrong, or the scan frame has no transform | set `topic: /scan`; `tf2_echo base_link lidar_link` |
| warnings about messages from the past or the future | a node or RViz2 does not use simulated time | `use_sim_time:=true`; start RViz2 with `-p use_sim_time:=true` |
| `ros2 action list` shows no `/navigate_to_pose` | the navigation lifecycle manager did not finish | check the lifecycle states and the Nav2 terminal |
| the robot does not move later although goals are accepted | `/cmd_vel` has the wrong subscriber, or another node also publishes `/cmd_vel` | `ros2 topic info /cmd_vel -v`; stop other commanders; do not use the Module 3 guard launch |
| conflicting or jumping `map → odom` | SLAM Toolbox, a separate AMCL or the temporary identity transform is still running | stop them; Nav2's AMCL must be the only publisher |
| a node uses `base_footprint` and fails with an unknown frame | the default parameter file still names `base_footprint` | set `base_link` in every entry that names the base frame |

## 14. Common mistakes

- Starting Nav2 without checking the sensor and transform names first.
- Leaving the default `base_footprint` or the default scan topic in the parameter file.
- Forgetting the initial pose, then wondering why the costmaps never appear.
- Running two localisation nodes, or the SLAM module's nodes, at the same time.
- Using the Module 3 safety launch file together with Nav2's own `/cmd_vel` publisher.
- Treating a finished launch command as proof that the stack is active.
- Sending goals before the lifecycle nodes are `active [3]`.

## 15. Recap

- Navigation needs a saved map, localisation (`map → odom`), a scan, odometry, the LiDAR transform and a velocity command interface; verify each with `ros2` commands and adapt the names to the robot.
- Frames: `map` (goals), `odom` (smooth odometry), `base_link` (the robot), `lidar_link` (the sensor); each transform has one publisher.
- `bringup_launch.py` starts localisation and navigation with a map, a parameter file and `use_sim_time`.
- The parameter file must name the robot's frames and topics; keep other defaults at first.
- Nav2 servers are lifecycle nodes: check that every node is `active [3]`, the actions exist and `map → base_link` is available.
- Nav2 must be the only publisher of `/cmd_vel`.

## 16. Knowledge check

1. Name four prerequisites for autonomous navigation and one command that verifies each.
2. Which transform does AMCL provide, and what happens if it is missing?
3. Why must the parameter file be edited for the Module 3 robot?
4. What does `active [3]` mean, and why check it?
5. Why do you start the simulation with `bringup.launch.py` rather than `whole_system.launch.py` in this module?
6. A costmap node keeps reporting that it timed out waiting for a transform from `base_link` to `map`. What do you check?

**Answers.** (1) for example the map (`ls ~/maps/lab`), the scan (`ros2 topic hz /scan`), odometry (`tf2_echo odom base_link`), the velocity interface (`ros2 topic info /cmd_vel -v`); (2) `map → odom`; Nav2 cannot place the robot in the map, so the costmaps and the planner wait or fail; (3) the defaults name a different base frame, scan topic and robot size; (4) the lifecycle node is active and doing its job; a node that is not active does nothing; (5) because the guard launch also publishes `/cmd_vel`, and Nav2 must be the only publisher; (6) that AMCL is active and has an initial pose, so that `map → odom` exists, and that nothing else publishes it.

---

## References

- ROS2 Humble documentation: https://docs.ros.org/en/humble/
- Nav2 documentation: https://docs.nav2.org/
- Nav2 getting started: https://docs.nav2.org/getting_started/index.html
- Nav2 configuration guide: https://docs.nav2.org/configuration/index.html
- Nav2 concepts: https://docs.nav2.org/concepts/index.html
- Nav2 repository: https://github.com/ros-navigation/navigation2
- REP 105 (coordinate frames for mobile platforms): https://www.ros.org/reps/rep-0105.html
- Nav2 getting started and installation: https://docs.nav2.org/getting_started/index.html
- Nav2 map server: https://docs.nav2.org/configuration/packages/configuring-map-server.html
- Nav2 AMCL: https://docs.nav2.org/configuration/packages/configuring-amcl.html
- Nav2 lifecycle manager: https://docs.nav2.org/configuration/packages/configuring-lifecycle.html

> The links above were not re-checked by the author while preparing this material. Confirm them before publishing.

