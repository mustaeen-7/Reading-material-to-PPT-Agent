# Setting Up SLAM Toolbox

## Learning objectives

After working through this reading you will be able to:

- explain what **SLAM Toolbox** does in a ROS2 system and what **online mapping** means;
- describe how the robot, LiDAR, odometry, TF transforms, SLAM Toolbox and the generated map fit together;
- list the topics, frames and transforms SLAM Toolbox requires;
- check that the simulated robot publishes `/scan` and odometry, and verify the TF relationships;
- install or verify the SLAM Toolbox package for ROS2 Humble;
- find the launch file and configuration for **online mapping**, and launch SLAM Toolbox with a simulated robot;
- verify that the SLAM node is running and publishing the expected outputs;
- match an observed symptom to the first thing to check for setup, dependency, scan-topic and transform questions, and apply the matching remedy.

## Prerequisites and assumptions

- **Ubuntu 22.04 LTS** with **ROS2 Humble** (Desktop).
- **The Module 3 simulation.** The simulator is **Gazebo Classic 11**, the robot is the **`scout`** differential-drive robot, and the code is the **`amr_sim`** package built in the Module 3 materials (workspace `/home/nxtwave/robot_ws/amr_ws` there; use your own path if it differs). In every terminal:

  ```bash
  source /opt/ros/humble/setup.bash
  source /usr/share/gazebo/setup.sh
  source ~/robot_ws/amr_ws/install/setup.bash        # your workspace's install folder
  ```



  **Supplementary terminal reminder.** A workspace is the folder where you build your ROS2 packages. **Sourcing** a setup file applies its settings to the terminal you run it in. The workspace's `install/setup.bash` makes the built `amr_sim` package available there. Use the path to your Module 3 workspace if it differs from the reference path. In each new terminal, source the three files in the order shown above.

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

The previous unit explained why a robot needs SLAM. This unit gets the software ready.

**Supplementary ROS2 refresher.** A **package** bundles software and related files; `slam_toolbox` is the package used in this unit. A **node** is a running part of a ROS2 system; `/slam_toolbox` is the node you expect after launching the mapper. A **topic** is a named channel for messages. A node that sends messages on a topic is a **publisher**, and the **message type** describes how those messages are structured.

SLAM Toolbox performs 2D SLAM using LiDAR scans and **TF**. A **frame** is a reference for position and orientation, and a **transform** describes the relationship between two frames. TF provides these relationships. The mapper uses them to locate the LiDAR relative to the robot base and to get the robot's estimated movement, called **odometry**. It does not need to read the `/odom` topic itself. It publishes an **occupancy-grid map** (a grid of free, occupied and unknown cells) and a separate transform from the map frame to the odometry frame.

Using it is mostly a matter of **making the robot's data and frames match what SLAM Toolbox expects**. Mapping proceeds once three things agree: the **topic names**, the **transforms** and the **clock**. The mapper can start before all three agree, so starting it is not by itself evidence that it is mapping. That is why this unit spends as much effort on **checking** as on launching.

### What can the scout tell the mapper?

Start from what the scout itself can report. It has two quite different kinds of information:

- **What it sees.** Its LiDAR measures distances to nearby surfaces such as walls, pillars and crates.
- **How it moved.** Its wheels give a first estimate of how far it has travelled and turned. This estimate is called **odometry**.

These answer different questions, and the mapper needs both. A LiDAR distance is always measured from where the sensor is *now*, so on its own it does not say where a wall sits on a shared map.

**Example: the same wall from two positions** (illustrative numbers, not a recorded run). The scout faces a wall and its LiDAR reads **2.0 m** straight ahead. The scout then drives forward and the LiDAR now reads **1.5 m** to the same wall.

- The new reading alone says only "the wall is 1.5 m in front of the sensor's current position". It does not say where that position is.
- If odometry reports that the scout moved **0.5 m** forward, the mapper can combine the two: 0.5 m travelled + 1.5 m remaining = 2.0 m from the starting point, which is where the wall was first seen. Both observations now place the wall in the same spot.
- Wheel estimates gather small errors over time; this gradual build-up is called **drift**. If odometry instead reported **0.6 m**, the same arithmetic (0.6 m + 1.5 m = 2.1 m) would place the wall 0.1 m further away than before. This is why SLAM Toolbox does more than add up odometry: as section 2 explains, it matches new scans against earlier ones and uses loop closure to correct accumulated error.

So the mapper needs the LiDAR distances *and* a way to relate each set of distances to the robot's estimated movement. The rest of this unit shows how SLAM Toolbox receives both in ROS2.

## 2. Mapping while the scout runs: what SLAM Toolbox does

**SLAM Toolbox** (a ROS2 package by Steve Macenski, `slam_toolbox`) is a 2D SLAM implementation for ROS2. In this module it is used for **online mapping**: it builds the map **while the robot is running**, from live sensor data. It is a graph-based SLAM system: it keeps a graph of robot poses and scans, matches new scans against earlier ones, and uses loop closure to correct accumulated error. (Details of the algorithm are beyond this module.)

**Think of it like sketching a floor plan while walking through a building.** You do not wait until you have seen every room; you add each wall to the sketch as it comes into view. In the same way, when the scout sees a lab wall from a new position, the mapper can begin updating the map before the scout has seen the whole lab. Here "online" means **using live data as it arrives**; it has nothing to do with being connected to the internet.

**Package or node?** Keep two ideas apart. The **package** `slam_toolbox` is the installed software and its files. The **node** `/slam_toolbox` is the mapper while it is actually running. Finding the package on your computer tells you it is installed; it does not tell you that a node is running or receiving data. Section 6 checks the package and section 9 checks the running node.

**What goes in and what comes out**, in plain words (the formal topic and frame names follow in section 3):

| | What it is | Why the mapper needs it or produces it |
|---|---|---|
| **In** | LiDAR distances (scans) | what the sensor sees |
| **In** | position links that locate the scout's sensor on the robot and track the robot's estimated movement | they let the mapper place each set of distances |
| **Out** | a 2D map made of free, occupied and unknown cells | the map itself |
| **Out** | a separate link between the map and the movement estimate | it connects the map to the scout's movement reference |

### Latest scan or every scan?

One complete set of LiDAR distance readings is called a **scan**, and a **launch file** tells ROS2 what to start. Two online modes are provided, and the difference between them is what the mapper does when new scans arrive while it is still busy with an earlier one.

**Example** (illustrative): the Module 3 LiDAR is documented at about 10 Hz, so a new scan arrives roughly every 0.1 s. Imagine the mapper is still working on one scan when two newer scans arrive.

- In **asynchronous** mode it moves on to the **newest** waiting scan; the older one may be skipped. The mapper keeps working with the most recent data, which is why this mode is usually chosen for a live robot.
- In **synchronous** mode it works through **each** scan in turn. If scans keep arriving faster than they can be processed, the mapper can fall further behind the live robot.

Both are live modes; they differ in how they handle incoming work. Asynchronous mode may skip scans when it is busy; synchronous mode processes every scan.

| Mode | Launch file | Behaviour |
|---|---|---|
| **online asynchronous** | `online_async_launch.py` | always processes the **most recent** scan; may skip scans if it falls behind; usually the choice for a live robot |
| **online synchronous** | `online_sync_launch.py` | processes **every** scan; can fall behind if the computer is slow |

This module uses the asynchronous mode.

## 3. Follow the scout's data

```text
Simulated scout
  LiDAR: /scan (LaserScan)                     ──┐
  Drive TF: odom → base_link (/tf)             ──┼─► SLAM Toolbox ──► /map (OccupancyGrid)
  Fixed TF: base_link → lidar_link (/tf_static) ──┘                └─► TF: map → odom

  /odom (Odometry) ──► inspection only; not an input to SLAM Toolbox
  /cmd_vel         ──► scout drive commands from teleoperation (next unit)
```

What each part contributes:

- **LiDAR** provides the scans (`/scan`, type `sensor_msgs/msg/LaserScan`).
- **Odometry** is the first estimate of how the robot moved. SLAM Toolbox uses that estimate through the transform `odom → base_link`, which can change as the robot moves.
- **The robot description** provides the fixed transform from the base to the LiDAR, `base_link → lidar_link` on the scout. The scan's `frame_id` names the frame in which its readings are expressed. The fixed transform lets the mapper relate those readings to the robot base.
- **SLAM Toolbox** publishes the map on `/map` (type `nav_msgs/msg/OccupancyGrid`) and the separate transform `map → odom`. The resulting chain is `map → odom → base_link → lidar_link`.

### Who provides each link?

Before SLAM Toolbox starts, the scout already has two links in its transform chain, and each comes from a different provider:

| Link | Provided by | Published on | What happens when the scout moves |
|---|---|---|---|
| `odom → base_link` (the drive link) | the `scout_diff_drive` Gazebo plugin | `/tf` | **changes**: the base moves relative to `odom` |
| `base_link → lidar_link` (the sensor mounting) | `robot_state_publisher` | `/tf_static` | **stays fixed**: the LiDAR is bolted to the base |

**Example.** Suppose the scout drives forward 1 m. The `odom → base_link` link changes to record that movement, but `base_link → lidar_link` stays exactly the same, because the LiDAR travels with the base. The mapper needs both: the drive link says where the base is, and the mounting link says where the sensor sits on the base.

A picture of the chain helps. Draw the frames as boxes in a row, `odom`, `base_link`, `lidar_link`, joined by arrows. The arrows describe relationships between frames ("this frame is positioned relative to that one"); they are not physical directions of travel. When SLAM Toolbox starts, it adds one more box, `map`, at the front of the row, joined to `odom` by the new `map → odom` link.

The scan's `frame_id` (`lidar_link` on the scout) names the reference its distances are measured in. Because `lidar_link` is joined through the chain to `base_link` and `odom`, every scan can be related back to the robot and its estimated movement.

The slash matters: `/odom` is a topic carrying odometry messages; `odom` is a coordinate frame. Inspect `/odom` to check that odometry messages are being published and to read their frame names. Then check TF separately: a message naming `odom` and `base_link` does not prove that the transform is available.

**Example.** The scout could publish `/odom` messages with `frame_id: odom` and `child_frame_id: base_link` while the `odom → base_link` transform the mapper needs is not available on TF. Seeing the topic tells you odometry messages exist; only a TF check (section 5.3) tells you the link is there. SLAM Toolbox reads its odometry from that TF link, not from the `/odom` topic.

## 4. Match the scout's names and clock: requirements checklist

A **parameter** is a setting the node reads when it starts. SLAM Toolbox's parameters tell it which names to look for: which topic carries the scans and which frames form the chain. Parameters select names that the robot already provides; changing a name in the settings does not create a transform that the robot is not publishing.

| Requirement | What SLAM Toolbox expects | Where it is set |
|---|---|---|
| Scan topic | `sensor_msgs/msg/LaserScan` on the topic named in `scan_topic` | parameter `scan_topic` |
| Odometry transform | `odom_frame → base_frame` | parameters `odom_frame`, `base_frame` |
| Sensor transform | `base_frame → LiDAR frame` (the `frame_id` of the scans) | robot description / `/tf_static` |
| Map frame | the frame in which the map is published | parameter `map_frame` |
| Time | consistent time stamps (simulated time if the simulator uses it) | launch argument `use_sim_time` |



**Supplementary explanation.** A timestamp says when a message or transform applies. To place a scan, SLAM Toolbox needs the robot's position relationship at the time of that scan. Even with matching frame names, a scan timed by Gazebo's clock may not line up with data timed by the computer's clock. Gazebo publishes simulated time on `/clock`; use the simulated-time settings shown for SLAM Toolbox in section 8 and RViz2 in section 9. If scans are dropped, check the transform chain and the clock settings rather than treating the warning as proof of a time mismatch.

**Use the same clock: an everyday comparison.** Two friends agree to meet "at 3 o'clock", but one reads a watch set to local time and the other a watch set to a different time zone. Each is correct by their own watch, yet they do not meet. Data in ROS2 behaves similarly: a scan timed by Gazebo's simulated clock and data timed by the computer's clock can both carry correct names and still not line up. The answer is to agree on one clock: Gazebo publishes simulated time on `/clock`, and every node you start separately that works with the simulation's data, here SLAM Toolbox and RViz2, follows that clock through `use_sim_time`.

Keep two checks apart: **matching names** (section 7) and **sharing time** (`use_sim_time`, sections 8 and 9) are independent. Getting one right does not settle the other.

The default configuration shipped with SLAM Toolbox typically uses `odom`, `map`, **`base_footprint`** as the base frame and `/scan`. The Module 3 `scout` has the base frame **`base_link`** (it has no `base_footprint`), so `base_frame` must be changed. A setting of `base_footprint` asks for a frame the scout does not have; the drive link `odom → base_link` ends at the scout's actual base, so the setting should name that base. The robot simulation module met the same setting in the diff-drive plugin, whose default base frame is also `base_footprint`.

### Worked example: which setting matches?

Suppose your checks show the following: the scout publishes `/scan` and `/odom`, and TF shows `odom → base_link`. The copied configuration still has `base_frame: base_footprint`. Which change matches this scout?

- **A.** Set `base_frame` to `base_link`.
- **B.** Have SLAM Toolbox use the `/odom` topic instead of TF.
- **C.** Switch to synchronous mapping.

**Answer: A.** The mapper looks up the TF link from `odom_frame` to the configured `base_frame`, so the setting should name the base frame that actually appears in the chain, `base_link`. Option B describes something SLAM Toolbox does not do: it gets odometry from TF, and `/odom` is for inspection only, so a healthy `/odom` topic does not change which base frame the mapper looks for. Option C changes which scans are processed, not which base link the mapper needs.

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
ros2 topic echo /scan --once --no-arr
```

You need a `LaserScan` topic with at least one publisher and a steady rate. If the listing does not show the expected topic, note what is missing rather than waiting for an echo on that name. Use the topic information to check the type and publisher count. Read one scan and note the topic name and the `frame_id` in its header. The Module 3 scout is documented as using `lidar_link` at about 10 Hz.

Check the rate separately:

```bash
ros2 topic hz /scan
```

**Supplementary terminal tip.** Use Ctrl+C to stop a continuing rate check before running another command in the same terminal. This also applies to the odometry rate check below. Until you measure a rate, record it as **not checked**, not as the documented Module 3 value.

### 5.2 Odometry

```bash
ros2 topic info /odom
ros2 topic hz /odom
ros2 topic echo /odom --once
```

`ros2 topic echo /odom --once` should print one `nav_msgs/msg/Odometry` message. Note the `frame_id` and `child_frame_id` fields (Module 3: `odom` and `base_link`, about 50 Hz).

### 5.3 Verify the existing links (transforms)

```bash
ros2 run tf2_ros tf2_echo odom base_link
ros2 run tf2_ros tf2_echo base_link lidar_link
ros2 run tf2_tools view_frames
```

- The first command checks `odom → base_link`. This transform can change when the scout moves, but the scout can stay still while you check that the link exists. Keeping the scout stationary is enough for both `tf2_echo` checks, because you are confirming that each link is present, not measuring movement.
- The second checks the fixed transform from `base_link` to `lidar_link` (Module 3: about `[0.080, 0.000, 0.080]` with no rotation).
- **Supplementary terminal tip.** `tf2_echo` can briefly report that a frame does not exist while it starts receiving transforms. If no transform follows, check the actual frame names and whether the link is being published. Use Ctrl+C to stop each echo before running the next command in the same terminal.
- `view_frames` writes a PDF of the transform tree to the current directory (and a `.gv` file; the file name contains `frames`). Before SLAM, expect the chain `odom → base_link → lidar_link` and **no `map` frame yet**. SLAM Toolbox will add `map → odom`. If the report omits `odom → base_link` while the simulator is using simulated time, retry with the simulation clock:

  ```bash
  ros2 run tf2_tools view_frames --ros-args -p use_sim_time:=true
  ```

  Open the new report and compare it with the individual link checks. The retry was checked with a substitute publisher in WSL2, not with Gazebo Classic or the `amr_sim` scout. Verify the tree on your system. If you do not open the report, the whole-tree check remains **not checked**, even if both individual links are present.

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

If any item is missing, complete it before moving on: SLAM Toolbox builds its map from the scan and both transforms, so all of them need to be in place before it can map. Compare the messages with TF as you go: the names in the scan and odometry messages tell you which links to look for, and the `tf2_echo` checks tell you whether those links exist.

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

`ros2 pkg prefix slam_toolbox` prints the package's **install location** (its prefix). The two `ls` commands use that location inside `$( ... )`, so the shell first runs `ros2 pkg prefix` and then lists the `launch` and `config` folders under it. You do not need to type the full path yourself.

Typically the launch directory contains `online_async_launch.py` and `online_sync_launch.py` (plus launch files for other modes), and the config directory contains `mapper_params_online_async.yaml` and `mapper_params_online_sync.yaml`. **Use the names you actually see.**

A **launch file** tells ROS2 what to start. A **launch argument** is an input that the file accepts. If your launch directory contains `online_async_launch.py`, list its arguments before starting the mapper:

```bash
ros2 launch slam_toolbox online_async_launch.py --show-args
```

The commands in sections 7 and 8 assume that your installation provides `online_async_launch.py` and `mapper_params_online_async.yaml` and that the argument list includes `slam_params_file` and `use_sim_time`. If a file or argument differs or is missing, check which package version is installed and consult the documentation for that version before adapting the commands. Use the confirmed name from your installation rather than an assumed one.

**Example.** Suppose the package is listed and the launch folder looks as expected, but the config folder shows a YAML file with a different name from `mapper_params_online_async.yaml`. The `cp` command in section 7 names that exact file, so on this machine it needs the confirmed file name in its place. The files installed on your machine are the authority: note the difference, look up the documentation for your installed version, and adapt the command to the confirmed file name.

## 7. Copy, then match the settings to your robot

The settings live in a **YAML** file, a plain-text format of `key: value` lines, where indentation shows which keys belong together. Copy the default configuration so you can edit it without touching the installed copy:

```bash
mkdir -p ~/slam_config
cp $(ros2 pkg prefix slam_toolbox)/share/slam_toolbox/config/mapper_params_online_async.yaml ~/slam_config/slam_params.yaml
```

Open `~/slam_config/slam_params.yaml` and edit only this copy. The excerpt is a guide to the settings in the YAML file; do not paste it over the full file. For the Module 3 scout, use `base_link` for `base_frame` if the copied file still says `base_footprint`. If `max_laser_range` is above the scout's 8.0 m limit (the inspected Humble file used `20.0`), set it to `8.0` as shown below. Confirm `/scan` and `mapping`, and check the frame names against section 5. Leave unrelated entries unchanged; the other values in the excerpt are **illustrative**. Save the copy and reopen it to confirm the settings before launching. If a required key is missing, check the installed configuration and version before proceeding.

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

**Example: from your notes to your settings.** The robot checks in section 5 supply the names; the copied file is where you write them. For the documented Module 3 scout (replace each value with what you actually observed):

| What you recorded in section 5 | Where it goes in the copy |
|---|---|
| scan topic `/scan`, type `sensor_msgs/msg/LaserScan` | `scan_topic: /scan` |
| odometry `frame_id: odom` | `odom_frame: odom` |
| odometry `child_frame_id: base_link`, and TF shows `odom → base_link` | `base_frame: base_link` |
| scan `frame_id: lidar_link`, joined to `base_link` in TF | no setting: the mapper finds it through TF |
| LiDAR valid range up to 8.0 m (Module 3 documentation) | `max_laser_range: 8.0` (at or below 8.0) |

After saving, reopen the copy and read these lines back. A saved `~/slam_config/slam_params.yaml` with the observed names, `mode: mapping` and `max_laser_range` no greater than 8.0 m is ready for the launch in section 8.

---

## 8. Predict, then launch SLAM Toolbox

**Predict first.** Before you launch, write down what you expect to appear once the mapper is running: the name of the node, the map topic and its message type, and the new link between coordinate frames. Use sections 2 and 3 to make your prediction, then compare it with the expected outputs in section 9 after launching. (The expected answers are `/slam_toolbox`, `/map` of type `nav_msgs/msg/OccupancyGrid`, and `map → odom`; treat them as expectations to check, not results you have already seen.)

Terminal 1 keeps running the simulation; the mapper is started separately. With the simulation running in Terminal 1, in **Terminal 3**:

```bash
ros2 launch slam_toolbox online_async_launch.py slam_params_file:=$HOME/slam_config/slam_params.yaml use_sim_time:=true
```

- `slam_params_file` points to your configuration.
- `use_sim_time:=true` makes the node use the simulator's clock. Omit it (or use `false`) for a robot that uses the real clock.

Leave this terminal running. The mapper now uses your saved configuration and the simulated clock. Starting the command is a step, not evidence: whether the node, the map and the new link are actually available is what section 9 checks.

## 8A. Code: keep mapping in the `amr_sim` package (optional)

So far SLAM Toolbox was started from the command line with a copied parameter file. An optional next step is to keep the mapping configuration and launch files in the **same `amr_sim` package** that holds the simulation, so you can reuse them without relying on a separate parameter file in your home folder. `slam.launch.py` starts SLAM Toolbox and, optionally, RViz2. Start the simulation separately, as shown in Step 5. This and the following units add a few files to the package; together with Module 5 they give you a **complete navigation stack for the differential-drive robot**. All paths are relative to your package folder, `~/robot_ws/amr_ws/src/amr_sim/` (the Module 3 workspace).

This is a **reuse option**: the standalone launch in section 8 is enough to verify the mapper, and the simulation still starts separately. An overview of what each file or step contributes:

| File or step | What it does |
|---|---|
| `config/slam_params.yaml` | the scout's mapping settings |
| `launch/slam.launch.py` | starts the installed asynchronous mapper with those settings and can also start RViz2 |
| `rviz/slam.rviz` | a saved RViz2 view with the map, scan, robot and TF displays |
| `setup.py` | selects which data files are installed with the package |
| `package.xml` | lists the software the package needs at run time |
| after any package change | build → source the installed workspace → launch |

**Example.** A settings file sitting in the source folder (`src/amr_sim/config/`) is not yet where the launch file looks. The launch file finds it in the package's **installed** share folder, so `setup.py` must list the folder and `colcon build` must install it (steps 4 and 5) before `slam.launch.py` can use it.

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

In this example, the `use_sim_time` launch argument is forwarded to SLAM Toolbox only. The optional RViz2 node is set directly to simulated time. Changing the launch argument does not change RViz2's clock setting.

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

> **Code status.** The launch file was executed once against stand-in launch modules to check the Python code (that the names it uses are defined and its imports are present). It was **not launched with ROS2**; argument names of the files it includes (for example `slam_params_file`, `map`, `params_file`) must be confirmed with `ros2 launch <package> <file> --show-args`.

## 9. Check three kinds of evidence: is SLAM Toolbox running and publishing?

Three separate facts show that mapping has started, and each needs its own check:

1. **Node:** the mapper is running (`/slam_toolbox` appears in the node list).
2. **Map:** `/map` is available with the expected message type and one publisher.
3. **TF:** the new `map → odom` link exists.

They are independent: seeing the node does not show that the map or the link is available, and the map topic does not show that the link is there. Record each one as a separate entry.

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

Record whether `/slam_toolbox` is listed, the type and publisher count for `/map`, and whether `map → odom` is available as separate results. Seeing the node does not prove either output is available. **Supplementary terminal tip.** Stop `tf2_echo` with Ctrl+C before using the same terminal for the rate check. Compare the measured map rate with the update period in your saved `map_update_interval`, not with the scan rate. Stop the rate check with Ctrl+C as well. If you do not measure the rate, record it as **not checked**.

**Worked numbers: from update interval to expected rate.** A rate in hertz is the number of messages per second, so one map every *T* seconds means an expected rate of about 1 ÷ *T* Hz:

| `map_update_interval` in your saved file | Expected `/map` rate | Compare with the scan |
|---|---|---|
| `5.0` (the value in the section 7 excerpt) | about 1 ÷ 5.0 = **0.2 Hz** | the scan is about 10 Hz, so roughly 50 scans arrive per map update |
| `2.0` (the value in the section 8A file) | about 1 ÷ 2.0 = **0.5 Hz** | roughly 20 scans per map update |

These are expectations derived from the setting, not measurements. In the substitute-publisher check in WSL2 (not Gazebo Classic or `amr_sim`), `ros2 topic hz /map` averaged about 0.200 Hz with a `map_update_interval` of 5.0, which agrees with the first row. A skipped rate check is recorded as **not checked**; it says nothing either way about the actual rate.

**Example: what proves mapping started?** Which of these is the best evidence that mapping has started?

- **A.** The `slam_toolbox` package is listed.
- **B.** The scout publishes `/scan` and `/odom`.
- **C.** `/slam_toolbox` is listed, `/map` has one publisher, and `map → odom` exists.

**Answer: C.** It combines the three kinds of evidence above: the mapper is running, it is publishing a map, and it provides the new link between the map and odometry frames. A is installation evidence (section 6), and B is part of the robot-readiness evidence (section 5): useful, but it shows neither the mapper's outputs nor the TF links it needs. A and B belong earlier in the workflow; C is the evidence after launch.

In **Terminal 4** start RViz2 with simulated time (the Module 3 materials explain why RViz needs it):

```bash
ros2 run rviz2 rviz2 --ros-args -p use_sim_time:=true
```

If you started the simulation with `rviz:=true`, the Module 3 configuration opens with `base_link` as the **Fixed Frame**. Set the Fixed Frame to `map`. Add a **Map** display on `/map` and a **LaserScan** display on `/scan`. If the map does not appear, use the viewer checks in section 11, including the Map display's **Durability Policy**.

**Supplementary explanation.** The Fixed Frame is the reference RViz2 uses to place the displays. With `map` selected, RViz2 uses TF to place the scan in the same reference as the grid. Near the starting position, expect a small, mostly unknown map, with scan returns along the visible walls. Check whether the returns line up with those walls. Record what you see or what does not line up. If the viewer is unavailable, mark the live display as **not checked**.

The terminal checks and the viewer answer different questions. If the terminal evidence above shows the node, a correctly typed `/map` with one publisher and the `map → odom` link, but the RViz2 view differs from what you expect, look at the viewer settings first (Fixed Frame, simulated time, Map topic and durability) before changing any mapping settings.

> **Verify locally.** These are expected results. The terminal checks were validated in WSL2 with a substitute publisher, not on Gazebo Classic or `amr_sim`. RViz2 was not run in validation, so the visual alignment remains a check to make on your own system.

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

**Expected observations and verification.** Use section 9 to check for `/slam_toolbox`, a publisher of `/map` with the expected message type, and the `map → odom` transform. In RViz2, expect a small map around the scout, with scan returns along the walls it can see. The lab's west wall, the north and south walls and the dividing wall are all within the LiDAR's documented 8 m range from the spawn. Record your local results, and distinguish a missing result from a check you did not make. The substitute-publisher checks in WSL2 do not verify these results on Gazebo Classic or `amr_sim`, and they did not include RViz2.

**If a result differs from the expectation.** Start from the symptom you recorded and use the symptom-to-check guide in section 11 to choose the first thing to check.

---

## 11. Choose the first check: symptoms and what to check

Use this guide when a result in section 5, 9 or 10 differs from what you expected. Start from what you actually observed (the first column), then make the check in the last column before changing any settings. Three habits make the guide easier to use:

- **Separate expected behaviour from a missing output.** While the scout is stationary, a small, mostly unknown map is the expected picture; it does not mean that scans are missing. The map grows as the scout drives (next unit).
- **Separate "missing" from "not checked".** A check you skipped is recorded as **not checked**; it is not evidence either way.
- **Work through the stages in order:** startup → scan input → TF and time → viewer. Questions about *who* publishes `/map` or `map → odom` form a separate branch (the last rows of the table).

Texts shown in *italics* or `code` in the first column are the literal messages printed by ROS2 or SLAM Toolbox.

| If you see … | What it usually points to | What to check or do |
|---|---|---|
| `Package 'slam_toolbox' not found` | the package is not installed, or ROS2 is not sourced in this terminal | `sudo apt install ros-humble-slam-toolbox`; source `/opt/ros/humble/setup.bash` |
| the launch file is not found | the file name used differs from the installed one | list the launch directory (section 6) and use the installed name |
| no `/map` topic | the node did not start, or has stopped running | read the launch terminal output; `ros2 node list` |
| warnings that scans or messages are dropped, for example *Message Filter dropping message ... the queue is full* | a transform that is not available, or time stamps that follow different clocks | check the transform chain (section 5.3); check `use_sim_time` |
| *Failed to compute odom pose* | the required odometry transform is not available, or the configured frame names differ from it | check `odom → base_link` as in section 5.3; if the link is present, check that `odom_frame` and `base_frame` match it; if it is missing, get the robot's TF publishing that link before relaunching SLAM Toolbox |
| the map stops growing when you expect new observations | the configured scan topic may differ from the published one, or may have no data; a small initial map is normal while the scout is stationary | use section 5.1 to check the scan topic and whether messages are arriving, then confirm that `scan_topic` in the copied file matches that topic |
| the map appears in RViz2 only briefly or not at all | no `/map` publisher yet, or a viewer setting | first check the `/map` type and publisher count as in section 9. If the publisher is missing, check node startup. Otherwise, confirm Fixed Frame `map`, simulated time, and Map topic `/map`. Try **Transient Local** durability so the display can receive an already published map from a compatible publisher. |
| the map or scan appears rotated relative to the walls | the LiDAR transform may not match the sensor mounting | for the scout, check `base_link → lidar_link` with `tf2_echo` as in section 5.3 |
| two nodes publish `/map` | another mapping or map-server node is running | stop the other node |
| `map → odom` conflicts or the robot jumps | the **temporary identity `map → odom` publisher** from the Module 3 frame audit (`static_transform_publisher --frame-id map --child-frame-id odom`) is still running | stop it; SLAM Toolbox must be the only publisher |
| RViz2 reports old or future messages | RViz2 was started without simulated time | start it with `--ros-args -p use_sim_time:=true` |

**Example: using the guide.** Suppose your section 9 record reads: `/slam_toolbox` listed; `/map` of type `nav_msgs/msg/OccupancyGrid` with one publisher; `map → odom` present; but nothing appears in RViz2. The publishing side has passed all three checks, so the matching row is "the map appears in RViz2 only briefly or not at all", and the first check is the viewer: Fixed Frame `map`, simulated time, Map topic `/map`, and **Transient Local** durability. Check these before changing any mapper settings.

**Another example.** The scout is parked at its spawn point, and RViz2 shows a small, mostly unknown map with scan returns along the nearby walls. That matches the expectation in section 9, so there is nothing to look up in the table; the map will grow once the scout is driven.

**Remapping a topic** instead of editing the file: add `--ros-args -r scan:=/your/scan` (for launch files, the launch argument or parameter file is the usual route; the parameter `scan_topic` is the reliable one).

## 12. Good setup habits

- Set `base_frame` to the robot's actual base frame: `base_link` for the Module 3 `scout`, in place of the shipped default (typically `base_footprint`).
- Add `use_sim_time:=true` whenever the simulator publishes `/clock`.
- Start SLAM Toolbox after the robot is publishing its data and transforms.
- Edit a copy of the configuration file and leave the installed file unchanged.
- Keep exactly one publisher of `map → odom`: SLAM Toolbox. Stop any other, including the temporary identity transform from Module 3, before launching.

## 13. Recap

- SLAM Toolbox does online 2D SLAM: it consumes scans and the `odom → base` transform, and publishes `/map` and `map → odom`.
- Check the **scan**, **odometry** and **transform chain** first; most setup questions come down to three agreements: matching names, available transforms and a shared clock.
- Verify the package, find the launch file (`online_async_launch.py`) and copy the config file (`mapper_params_online_async.yaml`).
- Set `odom_frame`, `base_frame` and `scan_topic` for your robot; launch with `use_sim_time:=true` when appropriate.
- Verify the `/slam_toolbox` node, `/map` publisher and `map → odom` transform.

**The whole workflow in four stages**, from robot checks to verified mapping:

1. **Check the scout:** scans, TF (the links between coordinate frames) and shared time.
2. **Match the settings:** the observed names, including `base_frame: base_link`.
3. **Launch:** start online asynchronous mapping.
4. **Verify:** `/slam_toolbox`, `/map` and `map → odom`, then compare the scan and map in RViz2.

The robot checks supply the names for the settings, and matching settings plus a shared clock let the mapper use the scans and TF. Use the stages forwards when setting up; when a result differs, go back to the first stage whose evidence is missing. Next: drive the scout to build a complete map.

## 14. Knowledge check

1. What inputs does SLAM Toolbox need, and what does it publish?
2. Why do you check the TF chain before launching SLAM Toolbox?
3. Which parameter must be changed for a robot whose base frame is `base_link`, if the default is `base_footprint`?
4. What is the difference between `online_async_launch.py` and `online_sync_launch.py`?
5. Name three things you check to confirm that SLAM Toolbox is running.
6. When the scout moves, which link in its transform chain changes, and which stays fixed?
7. The scout publishes `/odom` with `frame_id: odom` and `child_frame_id: base_link`. Does this show that SLAM Toolbox has the odometry link it needs? Why or why not?
8. With `map_update_interval: 5.0`, roughly what rate would you expect from `ros2 topic hz /map`?

**Answers.** (1) LiDAR scans, the `odom → base` transform and the `base → LiDAR` transform; it publishes `/map` and `map → odom`; (2) the transforms are what let SLAM Toolbox place each scan relative to the robot base and the odometry frame, so checking them first means the scans can be placed and used as soon as the mapper starts, rather than being dropped; (3) `base_frame`; (4) async processes the latest scan and may skip some, sync processes every scan; (5) the `/slam_toolbox` node in `ros2 node list`, the `/map` topic with one publisher, and a `map → odom` transform; (6) `odom → base_link` changes with motion; `base_link → lidar_link` stays fixed because the LiDAR is mounted on the base; (7) not on its own: the message names the frames, but SLAM Toolbox reads odometry from the TF link `odom → base_link`, which you confirm separately with `tf2_echo odom base_link`; (8) about 1 ÷ 5.0 = 0.2 Hz, far below the scan's roughly 10 Hz (an expectation, to be compared with your own measurement).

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

