# SLAM Toolbox Architecture and Setup

## Learning objectives

After working through this reading you will be able to:

- explain what **SLAM Toolbox** does in a ROS2 system and what **online mapping** means;
- describe how the robot, LiDAR, odometry, TF transforms, SLAM Toolbox and the generated map fit together;
- list the topics, frames and transforms SLAM Toolbox requires;
- check that the simulated robot publishes `/scan` and odometry, and verify the TF relationships;
- install or verify the SLAM Toolbox package for ROS2 Humble;
- find the launch file and configuration for **online mapping**, and launch SLAM Toolbox with a simulated robot;
- verify that the SLAM node is running and publishing the expected outputs;
- recognise and fix common setup, dependency, topic-remapping and transform errors.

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

Packages used in this unit (the others are used in later units):

```bash
sudo apt install ros-humble-slam-toolbox ros-humble-nav2-map-server ros-humble-nav2-lifecycle-manager \
                 ros-humble-nav2-amcl ros-humble-nav2-bringup ros-humble-teleop-twist-keyboard \
                 ros-humble-tf2-tools ros-humble-rviz2
```

The package name `ros-humble-slam-toolbox` follows the usual `ros-humble-<package>` pattern; confirm that it is available on your system with `apt-cache policy ros-humble-slam-toolbox`.

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, file names and thresholds are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

The launch-file names and parameter names below are taken from the SLAM Toolbox documentation as the author knows it. **Verify them against the files installed on your machine** (section 6 shows how); the installed version is the authority.

---

## 1. Introduction and motivation

The previous unit explained why a robot needs SLAM. This unit gets the software ready. SLAM Toolbox is a ready-made ROS2 package that performs 2D SLAM: it takes LiDAR scans and odometry in, and gives an occupancy-grid map and the map-to-odometry transform out. Using it is mostly a matter of **making the robot's data and frames match what SLAM Toolbox expects**. Most setup failures are not SLAM problems at all; they are a topic with a different name, a missing transform or a time mismatch. So this unit spends as much effort on **checking** as on launching.

## 2. What SLAM Toolbox does

**SLAM Toolbox** (a ROS2 package by Steve Macenski, `slam_toolbox`) is a 2D SLAM implementation for ROS2. In this module it is used for **online mapping**: it builds the map **while the robot is running**, from live sensor data. It is a graph-based SLAM system: it keeps a graph of robot poses and scans, matches new scans against earlier ones, and uses loop closure to correct accumulated error. (Details of the algorithm are beyond this module.)

Two online modes are provided:

| Mode | Launch file | Behaviour |
|---|---|---|
| **online asynchronous** | `online_async_launch.py` | always processes the **most recent** scan; may skip scans if it falls behind; usually the choice for a live robot |
| **online synchronous** | `online_sync_launch.py` | processes **every** scan; can fall behind if the computer is slow |

This module uses the asynchronous mode.

## 3. The data flow

```text
  Simulated robot                                    SLAM Toolbox                    Outputs
 ┌──────────────────────┐
 │ LiDAR   ──────────────── /scan  (LaserScan)  ───►┐
 │ odometry ─────────────── /odom  (Odometry)         │  slam_toolbox node  ───►  /map  (OccupancyGrid)
 │ TF:  odom → base_link ── /tf ─────────────────────►│                     ───►  TF: map → odom
 │ TF:  base_link → lidar_link  /tf_static ─────►┘
 └──────────────────────┘
        ▲
        └─── velocity commands (/cmd_vel), from teleoperation (next unit)
```

What each part contributes:

- **LiDAR** provides the scans (`/scan`, type `sensor_msgs/msg/LaserScan`).
- **Odometry** provides the first estimate of how the robot moved. SLAM Toolbox uses it through **TF**: the transform `odom → base_link`.
- **The robot description** provides the fixed transform from the robot base to the LiDAR (for example `base_link → laser`), needed to place scans correctly.
- **SLAM Toolbox** publishes the map on `/map` (type `nav_msgs/msg/OccupancyGrid`) and the transform `map → odom`.

SLAM Toolbox takes the odometry from TF; it does not need to read `/odom` itself. The `/odom` topic is still useful to **inspect** and is what you check to confirm that odometry exists.

## 4. Requirements checklist

| Requirement | What SLAM Toolbox expects | Where it is set |
|---|---|---|
| Scan topic | `sensor_msgs/msg/LaserScan` on the topic named in `scan_topic` | parameter `scan_topic` |
| Odometry transform | `odom_frame → base_frame` | parameters `odom_frame`, `base_frame` |
| Sensor transform | `base_frame → LiDAR frame` (the `frame_id` of the scans) | robot description / `/tf_static` |
| Map frame | the frame in which the map is published | parameter `map_frame` |
| Time | consistent time stamps (simulated time if the simulator uses it) | launch argument `use_sim_time` |

The default configuration shipped with SLAM Toolbox typically uses `odom`, `map`, **`base_footprint`** as the base frame and `/scan`. The Module 3 `scout` has the base frame **`base_link`** (it has no `base_footprint`), so `base_frame` must be changed. The robot simulation module met the same trap in the diff-drive plugin, whose default base frame is also `base_footprint`.

---

## 5. Check that the robot provides what SLAM needs

Start the simulation in **Terminal 1** and run the checks in **Terminal 2** (both sourced as in the prerequisites):

```bash
# Terminal 1
ros2 launch amr_sim bringup.launch.py
```

In the Module 3 simulation the expected names are `/scan`, `/odom`, `odom`, `base_link` and `lidar_link`. The checks below show whether your system agrees.

### 5.1 The scan

```bash
# Terminal 2
ros2 topic list -t | grep -i -E "LaserScan|Odometry"
ros2 topic info /scan -v
ros2 topic hz /scan
ros2 topic echo /scan --once --no-arr
```

You need a `LaserScan` topic with at least one publisher and a steady rate. Note the topic name and the `frame_id` in the header. (Module 3: about 10 Hz and `frame_id: lidar_link`.)

### 5.2 Odometry

```bash
ros2 topic info /odom
ros2 topic hz /odom
ros2 topic echo /odom --once
```

`ros2 topic echo /odom --once` should print one `nav_msgs/msg/Odometry` message. Note the `frame_id` and `child_frame_id` fields (Module 3: `odom` and `base_link`, about 50 Hz).

### 5.3 The transforms

```bash
ros2 run tf2_ros tf2_echo odom base_link
ros2 run tf2_ros tf2_echo base_link lidar_link
ros2 run tf2_tools view_frames
```

- The first command must print a transform that changes when the robot moves. If it reports that a frame does not exist, check the actual frame names.
- The second prints the fixed transform to the LiDAR (Module 3: about `[0.080, 0.000, 0.080]` with no rotation).
- `view_frames` writes a PDF of the transform tree to the current directory (a `.gv` file as well; the file name contains `frames`). It should show a chain from `odom` to `base_link` to `lidar_link`, and **no `map` frame yet**: SLAM Toolbox will add `map → odom`.

### 5.4 Optional: the Module 3 checking tools

The `amr_sim` package from Module 3 contains programs that check these same things:

```bash
ros2 run amr_sim sensor_rates --ros-args -p use_sim_time:=true -p topic:=scan -p type:=scan -p expected_rate:=10.0 -p expected_frame:=lidar_link
ros2 run amr_sim frame_inspector --ros-args -p use_sim_time:=true
```

`sensor_rates` compares the rate and frame of a sensor topic with the values you expect; `frame_inspector` compares the position of each frame with the robot design and reports `OK`, `OFFSET` or `MISSING`. Starting the system with `ros2 launch amr_sim whole_system.launch.py monitor:=true` runs these monitors automatically. (Their exact output is described in the Module 3 materials and is not reproduced here.)

**Example of the check results** (expected for the Module 3 simulation; not produced by the author):

```text
scan topic        : /scan   type sensor_msgs/msg/LaserScan   about 10 Hz   frame_id lidar_link
odometry topic    : /odom   frame_id odom   child_frame_id base_link   about 50 Hz
transform chain   : odom -> base_link -> lidar_link      (no map frame yet)
simulated time    : yes (/clock is published)
```

If any item is missing, fix it first; SLAM Toolbox cannot work around a missing scan or transform.

---

## 6. Install or verify SLAM Toolbox

```bash
ros2 pkg list | grep slam_toolbox
sudo apt install ros-humble-slam-toolbox
```

- If the first command prints `slam_toolbox`, the package is installed.
- Otherwise install it with `apt`, then open a new terminal (or `source /opt/ros/humble/setup.bash` again).

### Find the launch files and configuration

```bash
ros2 pkg prefix slam_toolbox
ls $(ros2 pkg prefix slam_toolbox)/share/slam_toolbox/launch
ls $(ros2 pkg prefix slam_toolbox)/share/slam_toolbox/config
```

Typically the launch directory contains `online_async_launch.py` and `online_sync_launch.py` (plus launch files for other modes), and the config directory contains `mapper_params_online_async.yaml` and `mapper_params_online_sync.yaml`. **Use the names you actually see.**

To list the arguments of the launch file:

```bash
ros2 launch slam_toolbox online_async_launch.py --show-args
```

The arguments of interest are `use_sim_time` and `slam_params_file`.

## 7. Configure for your robot

Copy the default configuration so you can edit it without touching the installed copy:

```bash
mkdir -p ~/slam_config
cp $(ros2 pkg prefix slam_toolbox)/share/slam_toolbox/config/mapper_params_online_async.yaml ~/slam_config/slam_params.yaml
```

Open `~/slam_config/slam_params.yaml` and check the parameters below. The excerpt shows the keys that matter most here (values are **illustrative**; the shipped file has many more entries, which you should leave unchanged for now):

```yaml
slam_toolbox:
  ros__parameters:
    # Frames and topics - these must match your robot
    odom_frame: odom
    map_frame: map
    base_frame: base_link
    scan_topic: /scan
    mode: mapping

    # Map
    resolution: 0.05
    max_laser_range: 8.0

    # When a new scan is processed and how often the map is published
    minimum_travel_distance: 0.5
    minimum_travel_heading: 0.5
    map_update_interval: 5.0
    do_loop_closing: true
```

| Parameter | Meaning | What to set |
|---|---|---|
| `odom_frame` | the odometry frame | the frame of your `odom → base` transform |
| `map_frame` | the frame of the map | normally `map` |
| `base_frame` | the robot base frame | **`base_link`** for the Module 3 `scout` (the shipped default is typically `base_footprint`) |
| `scan_topic` | the LiDAR scan topic | `/scan` for the Module 3 robot |
| `mode` | `mapping` builds a new map | keep `mapping` |
| `resolution` | map cell size in metres | 0.05 is a common choice |
| `max_laser_range` | longest range used from each scan | at most the sensor's real maximum range: **8.0 m** for the Module 3 LiDAR |
| `minimum_travel_distance`, `minimum_travel_heading` | how far or how much the robot must move before a new scan is processed | defaults are a reasonable start |
| `map_update_interval` | seconds between map publications | smaller values update the map display more often |
| `do_loop_closing` | corrects drift when places are revisited | keep `true` |

(Parameter names are from the SLAM Toolbox documentation; confirm that each appears in your installed file.)

---

## 8. Launch SLAM Toolbox

With the simulation running in Terminal 1, in **Terminal 3**:

```bash
ros2 launch slam_toolbox online_async_launch.py slam_params_file:=$HOME/slam_config/slam_params.yaml use_sim_time:=true
```

- `slam_params_file` points to your configuration.
- `use_sim_time:=true` makes the node use the simulator's clock. Omit it (or use `false`) for a robot that uses the real clock.

Leave this terminal running.

## 8A. Code: put SLAM in the `amr_sim` package

So far SLAM Toolbox was started from the command line with a copied parameter file. The next step is to make it part of the **same `amr_sim` package** that holds the simulation, so that the whole mapping set-up starts with one command and nothing depends on files scattered in your home folder. This and the following units add a few files to the package; together with Module 5 they give you a **complete navigation stack for the differential-drive robot**. All paths are relative to your package folder, `~/robot_ws/amr_ws/src/amr_sim/` (the Module 3 workspace).

> **About the reference workspace.** The readings and this code use the file names shown in the Module 3 readings (`bringup.launch.py`, `keyboard_drive`, `command_guard` and so on). The solution workspace uses different names for the same files, listed in its `RENAME_MAP.md` (for example `robot_lab.launch.py` for `bringup.launch.py`, and `teleop_key` for `keyboard_drive`). If you work from the solution workspace, use its names inside the launch files below.

Create the new folders (the package from Module 3 already has `launch`, `rviz` and `urdf`):

```bash
cd ~/robot_ws/amr_ws/src/amr_sim
mkdir -p config rviz maps
```

### Step 1: the parameter file, `config/slam_params.yaml`

```yaml
# SLAM Toolbox, online asynchronous mapping, for the Module 3 scout.
# Entries not listed here keep the values of the installed SLAM Toolbox.
slam_toolbox:
  ros__parameters:

    # Frames and topics: these must match the robot
    odom_frame: odom
    map_frame: map
    base_frame: base_link
    scan_topic: /scan
    mode: mapping

    use_sim_time: true
    debug_logging: false
    throttle_scans: 1
    transform_publish_period: 0.02      # publish map -> odom every 0.02 s
    map_update_interval: 2.0            # seconds between map updates (the map grows visibly in RViz2)
    resolution: 0.05                    # metres per map cell
    max_laser_range: 8.0                # the LiDAR's real maximum range
    minimum_time_interval: 0.5
    transform_timeout: 0.2
    tf_buffer_duration: 30.0
    stack_size_to_use: 40000000

    # When a new scan is processed: after this much movement
    use_scan_matching: true
    use_scan_barycenter: true
    minimum_travel_distance: 0.2
    minimum_travel_heading: 0.2
    scan_buffer_size: 10
    scan_buffer_maximum_scan_distance: 8.0

    # Loop closure: correct drift when a place is revisited
    do_loop_closing: true
    loop_search_maximum_distance: 3.0
    loop_match_minimum_chain_size: 10
    loop_match_maximum_variance_coarse: 3.0
    loop_match_minimum_response_coarse: 0.35
    loop_match_minimum_response_fine: 0.45
    link_match_minimum_response_fine: 0.1
    link_scan_maximum_distance: 1.5
```

What it does: the first block names the frames and topics of the `scout` (`base_link`, `/scan`, `odom`, `map`); `max_laser_range` matches the LiDAR's 8.0 m; `map_update_interval` of 2 s makes the map grow visibly in RViz2; the travel thresholds of 0.2 m and 0.2 rad make SLAM Toolbox process a new scan after a smaller movement than the shipped defaults, which suits a small lab; the last block turns on **loop closure**. The values are **examples**: entries you leave out keep the installed defaults, and every key name should be confirmed against `mapper_params_online_async.yaml` in your installed `slam_toolbox` (section 6).

### Step 2: the launch file, `launch/slam.launch.py`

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
    slam_dir = get_package_share_directory('slam_toolbox')

    # SLAM Toolbox in online asynchronous mode, with our parameter file
    slam_part = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(slam_dir, 'launch', 'online_async_launch.py')),
        launch_arguments={
            'slam_params_file': LaunchConfiguration('params'),
            'use_sim_time': LaunchConfiguration('use_sim_time'),
        }.items(),
    )

    # RViz2 with the mapping view (map, scan, robot, TF), using simulated time
    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        arguments=['-d', os.path.join(package_dir, 'rviz', 'slam.rviz')],
        parameters=[{'use_sim_time': True}],
        condition=IfCondition(LaunchConfiguration('rviz')),
        output='screen',
    )

    return LaunchDescription([
        DeclareLaunchArgument('params',
                              default_value=os.path.join(package_dir, 'config', 'slam_params.yaml'),
                              description='SLAM Toolbox parameter file'),
        DeclareLaunchArgument('use_sim_time', default_value='true',
                              description='true when Gazebo provides /clock'),
        DeclareLaunchArgument('rviz', default_value='true',
                              description='Set to false to run without RViz2'),
        slam_part,
        rviz_node,
    ])
```

What it does: it includes SLAM Toolbox's own `online_async_launch.py`, giving it your parameter file and `use_sim_time`, and optionally starts RViz2 with the mapping view of the next step. The simulation is started separately (or by `mapping.launch.py` in the next unit).

### Step 3: the RViz2 configuration, `rviz/slam.rviz`

It follows the style of the Module 3 `robot.rviz`: a short file that lists the displays. The Fixed Frame is `map`; the Map display uses *Transient Local* durability so that it receives the map that is already published.

```yaml
Panels:
  - Class: rviz_common/Displays
    Name: Displays
Visualization Manager:
  Class: ""
  Displays:
    - Class: rviz_default_plugins/Grid
      Enabled: true
      Name: Grid
    - Class: rviz_default_plugins/Map
      Enabled: true
      Name: Map
      Alpha: 0.8
      Color Scheme: map
      Topic:
        Depth: 1
        Durability Policy: Transient Local
        History Policy: Keep Last
        Reliability Policy: Reliable
        Value: /map
    - Class: rviz_default_plugins/LaserScan
      Enabled: true
      Name: LaserScan
      Size (m): 0.05
      Style: Flat Squares
      Color: 255; 0; 0
      Topic:
        Depth: 5
        History Policy: Keep Last
        Reliability Policy: Best Effort
        Value: /scan
    - Class: rviz_default_plugins/RobotModel
      Enabled: true
      Name: RobotModel
      Description Topic:
        Depth: 5
        Durability Policy: Transient Local
        History Policy: Keep Last
        Reliability Policy: Reliable
        Value: /robot_description
    - Class: rviz_default_plugins/TF
      Enabled: true
      Name: TF
      Show Names: false
  Enabled: true
  Global Options:
    Fixed Frame: map
    Frame Rate: 30
  Name: root
```

### Step 4: tell the package about the new folders

In `setup.py` add these two lines to the `data_files` list (next to the `rviz` line), so that `colcon build` installs the folders:

```python
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
        (os.path.join('share', package_name, 'maps'), glob('maps/*.yaml') + glob('maps/*.pgm')),
```

In `package.xml` add the dependencies of this module (next to the other `exec_depend` lines):

```xml
  <exec_depend>slam_toolbox</exec_depend>
  <exec_depend>nav2_map_server</exec_depend>
  <exec_depend>nav2_lifecycle_manager</exec_depend>
  <exec_depend>python3-yaml</exec_depend>
```

### Step 5: build and run

```bash
# Terminal 1: the simulation
ros2 launch amr_sim bringup.launch.py

# Terminal 2: build the package, then SLAM Toolbox with RViz2
cd ~/robot_ws/amr_ws && colcon build --packages-select amr_sim && source install/setup.bash
ros2 launch amr_sim slam.launch.py
```

(`colcon build` is needed once, and again after every change to the package. If the source folder was not `--symlink-install`ed, changes to YAML and launch files are only picked up after a rebuild.) Then verify as in section 9: the `/slam_toolbox` node, a `/map` publisher, the `map → odom` transform, and a small map in RViz2. To use another parameter file: `ros2 launch amr_sim slam.launch.py params:=/path/to/file.yaml`.

> **Code status.** The launch file was executed once against stand-in launch modules to catch Python mistakes (wrong names, missing imports). It was **not launched with ROS2**; argument names of the files it includes (for example `slam_params_file`, `map`, `params_file`) must be confirmed with `ros2 launch <package> <file> --show-args`.

## 9. Verify that SLAM Toolbox is running and publishing

In **Terminal 2**:

```bash
ros2 node list
ros2 topic list -t | grep -i map
ros2 topic info /map
ros2 run tf2_ros tf2_echo map odom
ros2 topic hz /map
```

| Check | Expected observation |
|---|---|
| `ros2 node list` | a node named `/slam_toolbox` |
| `ros2 topic list -t` | `/map` of type `nav_msgs/msg/OccupancyGrid` |
| `ros2 topic info /map` | one publisher (SLAM Toolbox) |
| `tf2_echo map odom` | a transform (initially close to zero translation and rotation) |
| `ros2 topic hz /map` | a low rate (the map is published every few seconds, not at scan rate) |

In **Terminal 4** start RViz2 with simulated time (the Module 3 materials explain why RViz needs it):

```bash
ros2 run rviz2 rviz2 --ros-args -p use_sim_time:=true
```

(If you started the simulation with `rviz:=true`, RViz opens with the Module 3 configuration, whose Fixed Frame is `base_link`; change it as below.) In RViz2: set the **Fixed Frame** to `map`, add a **Map** display with topic `/map`, and set the Map display's **Durability Policy** to **Transient Local** if the map does not appear. Also add a **LaserScan** display. At this point the map is small (the robot has barely moved) and mostly unknown.

> **Illustrative workflow, not a real result.** The check results above are examples of what a correctly set up system should show. The author has not run SLAM Toolbox.

---

## 10. Step-by-step practical activity

**Purpose.** Prepare and launch SLAM Toolbox with the Module 3 simulation, and prove that it is ready for mapping.

**Prerequisites.** The Module 3 environment; `ros-humble-slam-toolbox` installed.

1. **Terminal 1:** start the simulation: `ros2 launch amr_sim bringup.launch.py`.
2. **Terminal 2:** run the checks in sections 5.1 to 5.3 (and 5.4 if you wish) and write down: scan topic and frame, odometry topic, odom frame, base frame and laser frame, and whether simulated time is used.
3. Verify the package (section 6) and list the launch and config directories.
4. Copy the default configuration (section 7) and edit `odom_frame`, `base_frame` (`base_link`), `scan_topic` and `max_laser_range` to match your notes.
5. **Terminal 3:** launch SLAM Toolbox (section 8).
6. **Terminal 2:** run the verification checks (section 9).
7. **Terminal 4:** open RViz2 with simulated time; display the map and the scan.

**Expected observations and verification.** All rows of the table in section 9 are satisfied; RViz2 shows a small map around the robot, and the scan lies on the walls the robot can see (the lab's west wall, the north and south walls and the dividing wall are all within the LiDAR's 8 m range from the spawn).

**Likely errors.** See the troubleshooting table.

---

## 11. Troubleshooting

| Symptom | Likely cause | Remedy |
|---|---|---|
| `Package 'slam_toolbox' not found` | not installed, or ROS2 not sourced | `sudo apt install ros-humble-slam-toolbox`; source `/opt/ros/humble/setup.bash` |
| the launch file is not found | wrong file name | list the launch directory (section 6) and use the installed name |
| no `/map` topic | the node did not start, or crashed | read the launch terminal output; `ros2 node list` |
| warnings that scans or messages are dropped, for example *Message Filter dropping message ... the queue is full* | a missing transform, or mismatched time stamps | check the transform chain (section 5.3); check `use_sim_time` |
| *Failed to compute odom pose* | the `odom_frame → base_frame` transform is missing or the names do not match | fix `odom_frame` and `base_frame` in the parameter file |
| the node runs but the map never grows | the scan topic is wrong or has no data | set `scan_topic` correctly, or remap the topic; `ros2 topic hz` |
| the map appears in RViz2 only briefly or not at all | Map display QoS | set Durability Policy to Transient Local |
| the map or scan is at the wrong rotation | wrong LiDAR transform | check `base_link → laser` with `tf2_echo` |
| two nodes publish `/map` | another mapping or map-server node is running | stop the other node |
| `map → odom` conflicts or the robot jumps | the **temporary identity `map → odom` publisher** from the Module 3 frame audit (`static_transform_publisher --frame-id map --child-frame-id odom`) is still running | stop it; SLAM Toolbox must be the only publisher |
| RViz2 reports old or future messages | RViz2 was started without simulated time | start it with `--ros-args -p use_sim_time:=true` |

**Remapping a topic** instead of editing the file: add `--ros-args -r scan:=/your/scan` (for launch files, the launch argument or parameter file is the usual route; the parameter `scan_topic` is the reliable one).

## 12. Common mistakes

- Leaving the shipped default `base_frame` (typically `base_footprint`) in place when the robot's base frame is `base_link`, as it is for the Module 3 `scout`.
- Forgetting `use_sim_time:=true` with a simulator that publishes `/clock`.
- Starting SLAM Toolbox before the robot is publishing data and transforms.
- Editing the installed configuration file instead of a copy.
- Running two things that publish `map → odom` at once (including the temporary identity transform from Module 3).

## 13. Recap

- SLAM Toolbox does online 2D SLAM: it consumes scans and the `odom → base` transform, and publishes `/map` and `map → odom`.
- Check the **scan**, **odometry** and **transform chain** first; most failures are name, transform or time problems.
- Verify the package, find the launch file (`online_async_launch.py`) and copy the config file (`mapper_params_online_async.yaml`).
- Set `odom_frame`, `base_frame` and `scan_topic` for your robot; launch with `use_sim_time:=true` when appropriate.
- Verify the `/slam_toolbox` node, `/map` publisher and `map → odom` transform.

## 14. Knowledge check

1. What inputs does SLAM Toolbox need, and what does it publish?
2. Why do you check the TF chain before launching SLAM Toolbox?
3. Which parameter must be changed for a robot whose base frame is `base_link`, if the default is `base_footprint`?
4. What is the difference between `online_async_launch.py` and `online_sync_launch.py`?
5. Name three things you check to confirm that SLAM Toolbox is running.

**Answers.** (1) LiDAR scans, the `odom → base` transform and the `base → LiDAR` transform; it publishes `/map` and `map → odom`; (2) without the transforms scans cannot be placed correctly and SLAM fails or drops messages; (3) `base_frame`; (4) async processes the latest scan and may skip some, sync processes every scan; (5) the `/slam_toolbox` node in `ros2 node list`, the `/map` topic with one publisher, and a `map → odom` transform.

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

