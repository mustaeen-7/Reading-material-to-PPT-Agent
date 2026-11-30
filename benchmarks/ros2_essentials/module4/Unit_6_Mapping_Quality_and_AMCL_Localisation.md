# Diagnosing Mapping Quality and Introducing AMCL-Style Localisation

## Learning objectives

After working through this reading you will be able to:

- describe the characteristics of a useful 2D occupancy-grid map;
- recognise common mapping-quality problems: warped or duplicated walls, misaligned corridors, drift, missing walls or unexplored regions, noisy boundaries and unstable scan alignment;
- investigate such problems using `/map`, `/scan`, odometry, TF and node information, and distinguish **sensor-data**, **odometry** and **transform** problems;
- follow a systematic mapping-quality diagnosis workflow;
- explain what **localisation** means when a map already exists, and how **AMCL** estimates a pose with a particle-filter approach;
- contrast SLAM Toolbox mapping with AMCL-style localisation, and state the roles of the map, scan, odometry and transforms in localisation;
- list the preconditions for running AMCL, run an introductory AMCL workflow, and verify the output at a high level, including typical failure symptoms;
- summarise the complete workflow: mapping, saving, loading, quality diagnosis and localisation.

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

- A saved map from the earlier units: `~/maps/lab/lab_v1.yaml` and `.pgm` (your own names are fine).
- Packages for part B: `ros-humble-nav2-amcl`, `ros-humble-nav2-map-server`, `ros-humble-nav2-lifecycle-manager` and `ros-humble-nav2-bringup` (which provides the localisation launch file used below), plus `ros-humble-teleop-twist-keyboard` and `ros-humble-rviz2`.
- Part B uses the **Module 3 simulation**: the `scout` publishes LiDAR scans, odometry and the transform `odom → base_link`. Navigation itself (planning, controllers, goals) is **not** part of this module.
- Helpful Module 3 tools used below (all in the `amr_sim` package): `odom_vs_truth` (odometry error against the simulator's true pose), `sensor_rates` and `frame_inspector` (health checks), `keyboard_drive` (teleoperation).
- Terminal plan for Part B: **Terminal 1** simulation, **Terminal 2** localisation launch, **Terminal 3** RViz2, **Terminal 4** teleoperation, **Terminal 5** checks.
- **AMCL is included because the syllabus asks for AMCL-style localisation.** This reading introduces it; it does not teach Nav2 navigation.

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, file names and thresholds are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

---

## Part A — Diagnosing mapping quality

### 1. Introduction and motivation

A map can be *saved* without being *good*. A map with doubled walls or a bent corridor will mislead every program that uses it later. This part teaches you to **look at a map critically**, to find out **why** it is wrong, and to separate three families of causes: the sensor data, the odometry and the transforms.

### 2. What a useful map looks like

| Characteristic | What to look for |
|---|---|
| **Closed, thin walls** | each wall is one thin dark line, not two or a thick band |
| **Straight corridors and right angles** where the real environment has them | no bending or fanning |
| **Consistent geometry** | the outline closes when you return to the start; the size matches the real environment |
| **Complete coverage** | every area you need is explored; free space is bounded by walls |
| **Clean boundaries** | few isolated speckles; edges are not ragged |
| **Sensible unknown space** | unknown (grey) lies outside the explored area, not inside rooms |

### 3. Common problems, symptoms and where to look

| Symptom in the map | Typical causes | First things to check |
|---|---|---|
| **Warped or bent walls**, a corridor that curves | heading drift in odometry; fast turns | odometry test (section 5); slow down; revisit places |
| **Duplicated walls** (two parallel lines) | accumulated drift not corrected; loop not closed; scan matching failed | drive back through known places; check speed; check `do_loop_closing` |
| **Misaligned corridors**, parts that do not join | drift between visits; a long featureless corridor | more overlap; slower; add structure to the route |
| **Excessive drift** (shape slowly rotates or shifts) | odometry errors, wheel slip, time mismatch | odometry test; `use_sim_time`; transform checks |
| **Missing walls or unexplored regions** | not visited; range limit; sensor field of view; dark/transparent surfaces | revisit; compare `max_laser_range` with the sensor; check scan coverage |
| **Noisy or ragged boundaries** | sensor noise; moving objects; poor scan alignment | check scan stability; remove moving objects; slow down |
| **Unstable or jumping scan alignment** | timing problems; two transform publishers; very fast motion | check TF tree and clocks; check for duplicates |

### 4. The three families of causes

- **Sensor-data problems:** the LiDAR itself, or how its data reaches SLAM (range limits, noise, wrong frame, low rate, dropped messages).
- **Odometry problems:** the robot's own motion estimate is poor (wheel slip, wrong wheel parameters, drift).
- **Transform and timing problems:** frames are wrong, missing or duplicated; time stamps disagree (for example `use_sim_time` set in some nodes but not others).

The skill is to **isolate** which family a symptom belongs to, with small tests.

### 5. A systematic diagnosis workflow

Work through these steps in order, stopping when you find a fault.

| Step | Question | How to check | What a problem looks like |
|---|---|---|---|
| 1 | Is scan data present, steady and in the right frame? | `ros2 topic hz /scan`; `ros2 topic echo /scan --once --no-arr` (frame_id, range limits); Module 3: `ros2 run amr_sim sensor_rates --ros-args -p use_sim_time:=true -p topic:=scan -p type:=scan -p expected_rate:=10.0 -p expected_frame:=lidar_link` | rate far from 10 Hz or irregular; frame not `lidar_link`; `range_max` (8.0 m) smaller than `max_laser_range` |
| 2 | Is the scan **stable** when the robot is stationary? | in RViz2 with Fixed Frame `odom`, watch the LaserScan while the robot stands still | the scan lines jitter strongly or the shape rotates |
| 3 | Is **odometry** consistent? | Module 3: `ros2 run amr_sim odom_vs_truth --ros-args -p use_sim_time:=true`, then drive straight and turn; it compares the distance and angle from `/odom` with the true values from `/ground_truth`; see also the decay-time test below | a large and growing odometry error |
| 4 | Is the **transform tree** correct? | `ros2 run tf2_tools view_frames`; `ros2 run tf2_ros tf2_echo odom base_link`; `tf2_echo base_link lidar_link` (expected about `[0.080, 0.000, 0.080]`); Module 3: `ros2 run amr_sim frame_inspector --ros-args -p use_sim_time:=true` | missing frames; two parents for one frame (for example two `map → odom` publishers); the LiDAR frame rotated or offset |
| 5 | Is **time** consistent? | all nodes agree on `use_sim_time`; `ros2 topic echo /clock --once` | warnings about messages from the past or dropped by the message filter |
| 6 | Are the **SLAM settings** reasonable? | review the parameter file (`scan_topic`, `base_frame`, `max_laser_range`, `resolution`, travel thresholds, `do_loop_closing`) | a wrong frame or topic; settings far from the defaults |
| 7 | Was the **driving and environment** reasonable? | review the exploration: speed, coverage, loops; featureless corridors; moving objects | fast turns; no overlap; long empty corridors |

**Two advantages of the simulation.** The Module 3 robot lives in a world whose true layout is known, and `/ground_truth` gives its true pose. A real robot has neither, so on real hardware you would compare the map with a measured floor plan instead. Use the known lab dimensions from the previous unit (about 160 × 120 cells interior, doorway about 18 cells, pillars about 8 cells at 5 cm) as a ruler: a map whose room is clearly longer or shorter than 8 m, or whose walls are not parallel, has a drift or scale problem. `ros2 service call /reset_world std_srvs/srv/Empty` puts the world back to the start so that a test can be repeated (restart SLAM Toolbox afterwards).

#### The decay-time test: separating odometry from sensor problems

In RViz2 (started with `--ros-args -p use_sim_time:=true`) set the **Fixed Frame** to `odom` (not `map`) and set the LaserScan display's **Decay Time** to a few seconds so that recent scans stay visible. Then drive the robot slowly.

- If the old scan lines **stay on top of each other** (walls look thin), odometry and transforms are consistent over short distances; a mapping problem is more likely caused by SLAM settings, speed or environment.
- If the walls **smear or double** as you move, the odometry or the transforms (or timing) are inconsistent, because the scans are being placed with a wrong pose even before SLAM corrects it.

This is an **example technique**; it needs no extra software and is a good first test.

### 6. Practical activity: inspect a map and identify likely issues

**Purpose.** Practise reading a map critically and linking symptoms to causes.

**Prerequisites.** A saved map: either your own (`~/maps/lab/lab_v1`) or one supplied by your instructor. This reading does not include a real example map, because none was produced by the author. For the optional odometry test, the Module 3 simulation must be running.

**Steps**

1. Run the check script from the earlier unit on the YAML (`python3 check_map.py ~/maps/lab/lab_v1.yaml`) and note the size in metres. Does it match the lab (about 8.2 m × 6.2 m including the walls)?
2. Open the image in a viewer. For each item in section 2, write "good", "doubtful" or "bad".
3. For every doubtful or bad item, name the **symptom** from section 3 and propose a **likely cause family** (sensor, odometry, transform/timing, or driving/environment).
4. Choose the quickest test for each hypothesis from the workflow in section 5. Measure the room size, the doorway and a pillar in the map and compare them with the lab (previous unit).
5. If the simulation is running, perform the decay-time test (section 5) and run `odom_vs_truth` while driving a short loop; note how large the odometry error becomes.
6. Write a short conclusion: what is wrong, what you believe caused it, and how you would remap to improve it (for example slower driving, a loop closed at the end, more coverage).

**Expected observations.** A written diagnosis with a symptom, a hypothesis and a planned test for each issue. A map with no obvious problems is also a valid outcome; then record the checks that support that.

---

## Part B — Introducing AMCL-style localisation

### 7. Localisation when a map already exists

With a saved map, the robot no longer needs to build one. It needs to answer a different question: **"Where am I in this map?"** This is **localisation**. It is what makes a saved map useful: the robot can start in the building and find its position in the map that was made earlier.

### 8. What AMCL does

**AMCL** (Adaptive Monte Carlo Localisation) estimates the robot's pose `(x, y, θ)` in a **known** 2D map using a **particle filter**. In Nav2 it is provided by the package `nav2_amcl`. The idea, without mathematics:

1. **Particles.** The filter keeps many guesses ("particles") of where the robot might be. Each particle is a candidate pose.
2. **Predict.** When the robot moves, odometry says how far; every particle is moved by that amount plus a little random noise, since odometry is imperfect.
3. **Weigh.** For each particle, ask: "if the robot were here, would the current LiDAR scan look like the map?" Particles whose predicted scans match the map get a high weight; the others get a low weight.
4. **Resample.** Particles with low weights are dropped and good ones are duplicated. Over time the cloud of particles **converges** on the true pose.
5. **Output.** The estimated pose is published, together with the transform `map → odom` (the correction between odometry and the map).

At the start the filter needs a rough idea of where the robot is. You give it an **initial pose** (for example with RViz2's *2D Pose Estimate* tool); with a good initial pose the particles quickly converge.

**AMCL localises; it does not map.** It never changes the map: it only reads the map and decides where the robot is.

### 9. Mapping with SLAM Toolbox versus localisation with AMCL

| | **SLAM Toolbox (mapping)** | **AMCL (localisation)** |
|---|---|---|
| Needs a map first? | no | **yes** (loaded by the map server) |
| Output | a **new/updated map** and `map → odom` | the robot **pose** and `map → odom` |
| Changes the map? | yes | **no** |
| Typical use | exploring a new place | using a known place |
| Publishes `/map`? | yes | no (the map server does) |

**Only one of them should publish `map → odom` at a time.** Stop SLAM Toolbox before starting localisation.

### 10. Roles of the map, scan, odometry and frames

| Ingredient | Role in localisation |
|---|---|
| **Map** (from `map_server`, topic `/map`) | the reference against which scans are compared |
| **LiDAR scan** (`/scan`) | what the robot currently sees |
| **Odometry** (`odom → base_link` transform) | the motion estimate used to move the particles |
| **`base_link → laser` transform** | places the scan correctly relative to the robot |
| **`map → odom` transform** (published by AMCL) | links the odometry frame to the map frame |
| **Initial pose** (`/initialpose`) | the starting guess |

### 11. Preconditions

Before starting AMCL, check:

- a **valid saved map** (YAML and image) that matches the environment the robot is in;
- **suitable scan data**: a `LaserScan` topic with a correct frame, at a steady rate;
- **odometry** and the transform `odom → base_link` (names matching your configuration);
- the transform from the base to the LiDAR;
- **no other publisher** of `map → odom` (stop SLAM Toolbox);
- consistent **time** (`use_sim_time`) across all nodes;
- an initial pose you can give.

### 12. An introductory AMCL workflow

**Illustrative configuration.** Nav2 reads its settings from a parameter file. Copy the default file and edit only the `amcl` entries that must match your robot (the default file contains many settings for other Nav2 parts, which this module does not use):

```bash
mkdir -p ~/nav2_config
cp $(ros2 pkg prefix nav2_bringup)/share/nav2_bringup/params/nav2_params.yaml ~/nav2_config/localization_params.yaml
```

The important `amcl` entries (values **illustrative**; confirm each name in your copy):

```yaml
amcl:
  ros__parameters:
    use_sim_time: true
    base_frame_id: "base_link"
    odom_frame_id: "odom"
    global_frame_id: "map"
    scan_topic: scan
    laser_max_range: 8.0
    robot_model_type: "nav2_amcl::DifferentialMotionModel"
    laser_model_type: "likelihood_field"
    min_particles: 500
    max_particles: 2000
    tf_broadcast: true
    set_initial_pose: false
```

| Parameter | Meaning |
|---|---|
| `base_frame_id` | the robot base frame: **`base_link`** for the Module 3 `scout` (many examples use `base_footprint`) |
| `odom_frame_id` | the odometry frame |
| `global_frame_id` | the map frame |
| `scan_topic` | the LiDAR scan topic (`scan`, that is `/scan`) |
| `laser_max_range` | the longest scan range AMCL uses | the LiDAR's real maximum: 8.0 m |
| `robot_model_type` | the motion model; the differential-drive model suits a differential-drive robot |
| `laser_model_type` | how scans are compared with the map |
| `min_particles`, `max_particles` | the range of particle counts |
| `tf_broadcast` | whether AMCL publishes `map → odom` |
| `set_initial_pose` | whether to start from a configured pose (`initial_pose` with `x`, `y`, `z`, `yaw`) instead of waiting for one set in RViz2 |

**Launch (Terminal 2)**, with the simulation running in Terminal 1 and SLAM Toolbox stopped. Nav2 provides a launch file that starts the map server, AMCL and a lifecycle manager together:

```bash
ros2 launch nav2_bringup localization_launch.py --show-args
ros2 launch nav2_bringup localization_launch.py map:=$HOME/maps/lab/lab_v1.yaml params_file:=$HOME/nav2_config/localization_params.yaml use_sim_time:=true
```

The first command lists the launch arguments; use the names your installation shows (`map`, `params_file` and `use_sim_time` are expected). Because this launch file starts its **own** map server, do not start a separate one. SLAM Toolbox must **not** be running.

**Give the initial pose.** In **Terminal 3** start RViz2 (`ros2 run rviz2 rviz2 --ros-args -p use_sim_time:=true`; Fixed Frame `map`, Map display with Transient Local durability). Choose the **2D Pose Estimate** tool in the toolbar, click where the robot is on the map and drag in the direction it faces. If the map was built from the default spawn and the simulation was restarted with the default spawn, the robot is **at the map origin facing +x** (map position (0, 0), heading 0), because the map frame's origin is the pose the mapping run started from. (As optional alternatives, set `set_initial_pose: true` with `initial_pose: {x: 0.0, y: 0.0, z: 0.0, yaw: 0.0}` in the parameter file, or publish a `geometry_msgs/msg/PoseWithCovarianceStamped` on `/initialpose`.)

**Help the filter converge.** In **Terminal 4** drive the robot gently with `ros2 run amr_sim keyboard_drive` (add `--ros-args -r cmd_vel:=cmd_vel_in` if the safety layer runs) for a few metres, turning slowly.

### 12A. Code: localisation as a launch file, the initial pose, and the parameter file

The introductory workflow above used typed commands. This section turns it into package code, so that localisation, like mapping, starts with one command. Paths are relative to `~/robot_ws/amr_ws/src/amr_sim/`.

#### The parameter file, generated from the one Nav2 ships

Nav2's parameter file is long and its defaults belong to another robot. Instead of editing it by hand, a small tool **reads the installed default file, changes only the entries that depend on the `scout`, and writes `config/nav2_params.yaml`**. The default file itself is never modified. Save as `tools/make_nav2_params.py`:

```python
#!/usr/bin/env python3
"""Create config/nav2_params.yaml for the scout from the Nav2 parameter file that ships with Nav2.

It reads the installed default file, changes only the entries that depend on the robot, and writes a
new file; the default file itself is never modified.

Usage:
  python3 tools/make_nav2_params.py                       all robot-specific edits (localisation and navigation)
  python3 tools/make_nav2_params.py --only localization   only the AMCL edits (the SLAM module)
Options: --source FILE  --out FILE  --radius 0.25  --base-frame base_link  --scan-topic scan
"""
import argparse
import os
import sys

import yaml


def find_default():
    """Find nav2_bringup/params/nav2_params.yaml in the installed ROS2 prefixes."""
    for prefix in os.environ.get('AMENT_PREFIX_PATH', '').split(os.pathsep):
        candidate = os.path.join(prefix, 'share', 'nav2_bringup', 'params', 'nav2_params.yaml')
        if prefix and os.path.isfile(candidate):
            return candidate
    return None


def set_path(tree, path, value, notes):
    """Set tree[path[0]][path[1]]... = value, recording the change or a warning."""
    node = tree
    for key in path[:-1]:
        if not isinstance(node, dict) or key not in node:
            notes.append(f'WARNING: {".".join(path)} not found (missing "{key}"); skipped')
            return
        node = node[key]
    old = node.get(path[-1], '(not set)') if isinstance(node, dict) else '(not set)'
    node[path[-1]] = value
    if old == value:
        notes.append(f'ok  {".".join(path)} = {value} (already correct)')
    else:
        notes.append(f'set {".".join(path)}: {old} -> {value}')


def set_sim_time(tree, notes, trail=()):
    """Set use_sim_time: true wherever the file has a use_sim_time entry."""
    if isinstance(tree, dict):
        for key, value in tree.items():
            if key == 'use_sim_time':
                if value is not True:
                    tree[key] = True
                    notes.append(f'set {".".join(trail + (key,))}: {value} -> True')
            else:
                set_sim_time(value, notes, trail + (key,))


def patch(params, radius=0.25, base_frame='base_link', scan_topic='scan', only=None):
    """Apply the scout's edits to a loaded parameter file. Returns the list of notes."""
    notes = []
    amcl = ['amcl', 'ros__parameters']
    set_path(params, amcl + ['base_frame_id'], base_frame, notes)
    set_path(params, amcl + ['scan_topic'], scan_topic, notes)
    set_path(params, amcl + ['laser_max_range'], 8.0, notes)
    set_path(params, amcl + ['set_initial_pose'], True, notes)
    set_path(params, amcl + ['initial_pose'], {'x': 0.0, 'y': 0.0, 'z': 0.0, 'yaw': 0.0}, notes)
    if only != 'localization':
        set_path(params, ['bt_navigator', 'ros__parameters', 'robot_base_frame'], base_frame, notes)
        set_path(params, ['bt_navigator', 'ros__parameters', 'odom_topic'], '/odom', notes)
        for costmap in ('local_costmap', 'global_costmap'):
            section = [costmap, costmap, 'ros__parameters']
            set_path(params, section + ['robot_base_frame'], base_frame, notes)
            set_path(params, section + ['robot_radius'], radius, notes)
            node = params.get(costmap, {}).get(costmap, {}).get('ros__parameters', {})
            if 'footprint' in node:                      # a footprint would override the radius
                del node['footprint']
                notes.append(f'removed {costmap}.{costmap}.ros__parameters.footprint (the radius is used)')
        set_path(params, ['local_costmap', 'local_costmap', 'ros__parameters', 'voxel_layer', 'scan', 'topic'],
                 '/' + scan_topic.lstrip('/'), notes)
        set_path(params, ['global_costmap', 'global_costmap', 'ros__parameters', 'obstacle_layer', 'scan', 'topic'],
                 '/' + scan_topic.lstrip('/'), notes)
    set_sim_time(params, notes)
    return notes


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--source', default=None)
    parser.add_argument('--out', default=os.path.join(os.path.dirname(__file__), '..', 'config', 'nav2_params.yaml'))
    parser.add_argument('--radius', type=float, default=0.25)
    parser.add_argument('--base-frame', default='base_link')
    parser.add_argument('--scan-topic', default='scan')
    parser.add_argument('--only', choices=['localization'], default=None)
    args = parser.parse_args()
    source = args.source or find_default()
    if not source or not os.path.isfile(source):
        sys.exit('Could not find the default nav2_params.yaml. Is ROS2 (and nav2_bringup) sourced? Use --source FILE.')
    with open(source, encoding='utf-8') as handle:
        params = yaml.safe_load(handle)
    notes = patch(params, args.radius, args.base_frame, args.scan_topic, args.only)
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as handle:
        yaml.safe_dump(params, handle, default_flow_style=False, sort_keys=False)
    print(f'Read   {source}')
    print('\n'.join(notes))
    print(f'Wrote  {out}')
    if any(n.startswith('WARNING') for n in notes):
        print('Some entries were not found: check the default file of your Nav2 version.')


if __name__ == '__main__':
    main()
```

Run it for localisation only (the navigation edits are added by the same tool in Module 5):

```bash
cd ~/robot_ws/amr_ws/src/amr_sim
python3 tools/make_nav2_params.py --only localization
```

What it changes, with the values for the `scout`: `amcl.base_frame_id` to `base_link` (the shipped default names another frame), `scan_topic` to `scan`, `laser_max_range` to 8.0 (the LiDAR's real range), `set_initial_pose` to `true` with the initial pose at the **map origin** `(0, 0, 0)` (the robot's spawn pose, because the map frame starts there), and `use_sim_time` to `true` everywhere. It prints each change, so you can read what it did.

**Example of its output** (produced by running the tool on a small *mock* of the default file, not on the real Nav2 file; the real output lists more entries):

```text
Read   /tmp/mock_default.yaml
set amcl.ros__parameters.base_frame_id: base_footprint -> base_link
ok  amcl.ros__parameters.scan_topic = scan (already correct)
set amcl.ros__parameters.laser_max_range: 100.0 -> 8.0
set amcl.ros__parameters.set_initial_pose: (not set) -> True
set amcl.ros__parameters.initial_pose: (not set) -> {'x': 0.0, 'y': 0.0, 'z': 0.0, 'yaw': 0.0}
...
Wrote  /tmp/mock_out.yaml
```

If the tool prints `WARNING ... not found`, the shipped file of your Nav2 version has a different structure: open it and make that edit by hand. It needs ROS2 sourced (it looks for `nav2_bringup` in `AMENT_PREFIX_PATH`) or `--source FILE`.

#### The helper module `amr_sim/goal_math.py`

The initial-pose node needs a yaw-to-quaternion function; Module 5 reuses the same module for goals, places and path lengths:

```python
"""Helpers for navigation goals: quaternions, frames, named places, path length."""
import math

import yaml

SPAWN_X, SPAWN_Y = -3.0, 0.5       # default spawn of the scout in the Gazebo world (facing +x)


def yaw_to_quaternion(yaw):
    """Quaternion (x, y, z, w) for a rotation of yaw radians about z."""
    return (0.0, 0.0, math.sin(yaw / 2.0), math.cos(yaw / 2.0))


def quaternion_to_yaw(q):
    """Yaw in radians from a quaternion (x, y, z, w)."""
    x, y, z, w = q
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


def world_to_map(x, y):
    """Gazebo world position -> map position, for a map built from the default spawn (yaw 0)."""
    return (x - SPAWN_X, y - SPAWN_Y)


def map_to_world(x, y):
    """Map position -> Gazebo world position, for the same map."""
    return (x + SPAWN_X, y + SPAWN_Y)


def inflation_cost(distance, inscribed=0.25, inflation_radius=0.55, scaling=3.0):
    """Costmap cost (0..254) at a distance (m) from the nearest obstacle."""
    if distance <= 0.0:
        return 254                                   # lethal
    if distance <= inscribed:
        return 253                                   # inscribed
    if distance <= inflation_radius:
        return int(252 * math.exp(-scaling * (distance - inscribed)))
    return 0


def path_length(points):
    """Length in metres of a polyline given as [(x, y), ...]."""
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:]))


def load_places(path):
    """Read a places file. Returns (places, route): places maps a name to (x, y, yaw)."""
    with open(path, encoding='utf-8') as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict) or 'places' not in data:
        raise ValueError(f'{path}: the file needs a "places:" section')
    places = {}
    for name, entry in data['places'].items():
        try:
            places[name] = (float(entry['x']), float(entry['y']), float(entry.get('yaw', 0.0)))
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f'{path}: place "{name}" needs numeric x and y ({error})') from error
    route = list(data.get('route', []))
    for name in route:
        if name not in places:
            raise ValueError(f'{path}: the route names "{name}", which is not in "places"')
    return places, route


if __name__ == '__main__':
    for name, yaw in (('0', 0.0), ('pi/2', math.pi / 2), ('-pi/2', -math.pi / 2), ('pi', math.pi)):
        q = yaw_to_quaternion(yaw)
        print(f'yaw {name:6} ->', tuple(round(v, 4) for v in q), ' back:', round(quaternion_to_yaw(q), 4))
```

#### The initial-pose node `amr_sim/initial_pose.py`

Instead of clicking *2D Pose Estimate* in RViz2, this node publishes the initial pose once:

```python
import time

import rclpy
from geometry_msgs.msg import PoseWithCovarianceStamped
from rclpy.node import Node

from amr_sim.goal_math import yaw_to_quaternion


class InitialPose(Node):
    """Publish one initial pose for AMCL on /initialpose, then stop."""

    def __init__(self):
        super().__init__('initial_pose')
        self.declare_parameter('x', 0.0)
        self.declare_parameter('y', 0.0)
        self.declare_parameter('yaw', 0.0)
        self.declare_parameter('wait_s', 10.0)
        self.pub = self.create_publisher(PoseWithCovarianceStamped, 'initialpose', 10)

    def build(self):
        msg = PoseWithCovarianceStamped()
        msg.header.frame_id = 'map'
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.pose.pose.position.x = self.get_parameter('x').value
        msg.pose.pose.position.y = self.get_parameter('y').value
        qx, qy, qz, qw = yaw_to_quaternion(self.get_parameter('yaw').value)
        msg.pose.pose.orientation.x = qx
        msg.pose.pose.orientation.y = qy
        msg.pose.pose.orientation.z = qz
        msg.pose.pose.orientation.w = qw
        # The same uncertainty RViz2 uses for its "2D Pose Estimate" tool
        msg.pose.covariance[0] = 0.25        # x variance
        msg.pose.covariance[7] = 0.25        # y variance
        msg.pose.covariance[35] = 0.06853891945200942   # yaw variance
        return msg


def main(args=None):
    rclpy.init(args=args)
    node = InitialPose()
    deadline = time.time() + node.get_parameter('wait_s').value
    while rclpy.ok() and node.pub.get_subscription_count() == 0 and time.time() < deadline:
        rclpy.spin_once(node, timeout_sec=0.2)
    if node.pub.get_subscription_count() == 0:
        node.get_logger().error('Nobody listens to /initialpose: is AMCL running?')
    else:
        for _ in range(3):                      # a few repeats make sure AMCL gets it
            node.pub.publish(node.build())
            rclpy.spin_once(node, timeout_sec=0.3)
        node.get_logger().info('Initial pose sent.')
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
```

```bash
ros2 run amr_sim initial_pose --ros-args -p use_sim_time:=true                    # the map origin, facing +x
ros2 run amr_sim initial_pose --ros-args -p use_sim_time:=true -p x:=3.0 -p y:=0.95 -p yaw:=0.0   # another start
```

What it does: it waits (up to `wait_s` seconds) until something subscribes to `/initialpose`, then publishes a `PoseWithCovarianceStamped` in the `map` frame, with the same uncertainty RViz2 uses for its pose-estimate tool, three times. It reports an error if AMCL is not running.

#### The RViz2 view, `rviz/nav.rviz`

The same short style as `slam.rviz`, with the saved map, the two costmaps (they appear once Nav2 runs in Module 5), the scan, the planned paths and the footprint. Fixed Frame is `map`:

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
      Alpha: 0.7
      Color Scheme: map
      Topic:
        Depth: 1
        Durability Policy: Transient Local
        History Policy: Keep Last
        Reliability Policy: Reliable
        Value: /map
    - Class: rviz_default_plugins/Map
      Enabled: true
      Name: Global costmap
      Alpha: 0.4
      Color Scheme: costmap
      Topic:
        Depth: 1
        Durability Policy: Volatile
        History Policy: Keep Last
        Reliability Policy: Reliable
        Value: /global_costmap/costmap
    - Class: rviz_default_plugins/Map
      Enabled: true
      Name: Local costmap
      Alpha: 0.6
      Color Scheme: costmap
      Topic:
        Depth: 1
        Durability Policy: Volatile
        History Policy: Keep Last
        Reliability Policy: Reliable
        Value: /local_costmap/costmap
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
    - Class: rviz_default_plugins/Path
      Enabled: true
      Name: Global plan
      Color: 0; 200; 0
      Topic:
        Depth: 5
        History Policy: Keep Last
        Reliability Policy: Reliable
        Value: /plan
    - Class: rviz_default_plugins/Path
      Enabled: true
      Name: Local plan
      Color: 255; 140; 0
      Topic:
        Depth: 5
        History Policy: Keep Last
        Reliability Policy: Reliable
        Value: /local_plan
    - Class: rviz_default_plugins/Polygon
      Enabled: true
      Name: Robot footprint
      Topic:
        Depth: 5
        History Policy: Keep Last
        Reliability Policy: Reliable
        Value: /local_costmap/published_footprint
    - Class: rviz_default_plugins/RobotModel
      Enabled: true
      Name: RobotModel
      Description Topic:
        Depth: 5
        Durability Policy: Transient Local
        History Policy: Keep Last
        Reliability Policy: Reliable
        Value: /robot_description
  Enabled: true
  Global Options:
    Fixed Frame: map
    Frame Rate: 30
  Name: root
```

#### The launch file, `launch/localization.launch.py`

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

    # Nav2's localisation launch file: map server + AMCL + a lifecycle manager
    localization = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(nav2_dir, 'launch', 'localization_launch.py')),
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
        localization,
        rviz_node,
    ])
```

What it does: it includes Nav2's `localization_launch.py` (map server, AMCL and a lifecycle manager) with the package's saved map and the parameter file that the tool just generated, and starts RViz2 with `nav.rviz`.

#### Run the localisation

```bash
# Terminal 1: the simulation (the robot spawns at the default pose, the map origin)
ros2 launch amr_sim bringup.launch.py

# Terminal 2: build once, then localisation (SLAM Toolbox must not be running)
cd ~/robot_ws/amr_ws && colcon build --packages-select amr_sim && source install/setup.bash
ros2 launch amr_sim localization.launch.py

# Terminal 3: only if you did not enable set_initial_pose
ros2 run amr_sim initial_pose --ros-args -p use_sim_time:=true

# Terminal 4: drive a little (so that the particles converge), then verify as in section 13
ros2 run amr_sim keyboard_drive
```

Verify with the checks of section 13: `ros2 lifecycle get /amcl`, `tf2_echo map base_link`, the scan on the map walls in RViz2, and the comparison of `/amcl_pose` with `/ground_truth`.

#### Everything this module adds to the package

```text
amr_sim/
├── config/
│   ├── slam_params.yaml           (unit 2)
│   └── nav2_params.yaml           (made by tools/make_nav2_params.py)
├── launch/
│   ├── slam.launch.py             (unit 2)
│   ├── mapping.launch.py          (unit 3)
│   ├── map_server.launch.py       (unit 5)
│   └── localization.launch.py     (this unit)
├── rviz/
│   ├── slam.rviz                  (unit 2)
│   └── nav.rviz                   (this unit)
├── maps/                          (your saved map: lab_v1.yaml and lab_v1.pgm, unit 4)
├── tools/
│   ├── save_map.sh, install_map.sh   (unit 4)
│   └── make_nav2_params.py        (this unit)
└── amr_sim/
    ├── map_stats.py, map_progress.py (unit 3)
    ├── map_check.py               (unit 4)
    ├── goal_math.py, initial_pose.py (this unit)
```

and the `entry_points` of `setup.py` gain `map_stats`, `map_progress`, `map_check` and `initial_pose` (the lines are shown in each unit; the complete `setup.py` is in the Module 5 readings). With these files, a student can **map the lab, save and install the map, load it, and localise the robot in it** using only commands from this module.

> **Code status.** The Python files were syntax-checked, and their logic (argument parsing, file loading, calculations) was tested on a computer with the ROS2 libraries replaced by stand-ins. They were **not run with ROS2, Gazebo or Nav2**: expect to debug on the first real run.

> **Code status.** The launch file was executed once against stand-in launch modules to catch Python mistakes (wrong names, missing imports). It was **not launched with ROS2**; argument names of the files it includes (for example `slam_params_file`, `map`, `params_file`) must be confirmed with `ros2 launch <package> <file> --show-args`.

### 13. Verify the localisation (high level)

```bash
ros2 lifecycle get /map_server
ros2 lifecycle get /amcl
ros2 topic echo /amcl_pose --once
ros2 run tf2_ros tf2_echo map odom
```

| Check | Expected observation |
|---|---|
| `ros2 lifecycle get /amcl` | `active [3]` (and the same for `/map_server`) |
| `ros2 topic echo /amcl_pose --once` | one `geometry_msgs/msg/PoseWithCovarianceStamped` in frame `map` |
| `tf2_echo map odom` | a transform now exists |
| RViz2 | the LaserScan display lines up with the map walls; if the Nav2 particle-cloud display is available, the particles form a tight cluster around the robot after some movement |
| after moving | the estimated pose follows the robot; it does not jump around |
| **ground-truth check** (simulation only) | `ros2 topic echo /amcl_pose --once` and `ros2 topic echo /ground_truth --once --no-arr` agree once you convert between frames: map position ≈ world position + (3.0, −0.5) for the default spawn; the difference is your localisation error |

Before AMCL has an initial pose, the scan is not aligned with the map: that is expected.

### 14. Typical failure symptoms

| Symptom | Likely cause | Remedy |
|---|---|---|
| particles spread over the whole map and do not converge | no or wrong initial pose; poor scan; map does not match the environment | set the initial pose again; check scan frame and rate; check the map |
| the estimated pose **jumps** or drifts away | poor odometry; featureless area; wrong laser transform | check odometry and transforms (Part A workflow) |
| scan rotated or offset against the map | wrong initial heading; wrong laser frame | repeat the initial pose with the correct heading; check `base_link → laser` |
| `map` frame does not exist / no `map → odom` | AMCL not active, or no initial pose yet, or lifecycle not started | `ros2 lifecycle get /amcl`; give the initial pose; check the launch output |
| messages that the initial pose could not be transformed in time | frames or time mismatch | check `odom_frame_id`, `base_frame_id`, `use_sim_time` |
| nothing happens when moving | `scan_topic` or `base_frame_id` wrong | match the configuration to the real names |
| conflicting transforms, a flickering robot | SLAM Toolbox, the Module 3 temporary identity transform, or another node also publishes `map → odom` | stop it |
| the scan is misaligned from the start although the robot has not moved | the robot did not respawn at the pose the map started from (or the initial pose was given elsewhere) | respawn at the default spawn, or give the correct pose; remember the map frame is the starting pose, not the Gazebo world frame |
| the map is not displayed | map server inactive, wrong path, QoS | check `/map_server` state and the YAML path (earlier unit) |

### 15. Step-by-step practical activity: localise in the saved map

**Purpose.** Run AMCL against the saved map and verify, at a high level, that the robot is localised. **This is not a navigation exercise**; do not send goals.

**Prerequisites.** All items above; SLAM Toolbox stopped; the simulated robot running; a copy of the parameter file edited for your robot's frames and scan topic.

**Steps**

1. **Terminal 1:** start the simulation (`ros2 launch amr_sim bringup.launch.py`); the robot spawns at the default pose.
2. **Terminal 5:** verify the preconditions (section 11): scan and odometry (`ros2 topic hz /scan`, `tf2_echo odom base_link`), and that `ros2 node list` shows no `/slam_toolbox`. Make sure the Module 3 temporary identity `map → odom` publisher is **not** running.
3. Check the saved map: `ls ~/maps/lab/` and `cat ~/maps/lab/lab_v1.yaml`.
4. Edit `~/nav2_config/localization_params.yaml` (`amcl` section): `base_frame_id: "base_link"`, `odom_frame_id: "odom"`, `scan_topic: scan`, `laser_max_range: 8.0`, `use_sim_time: true`.
5. **Terminal 2:** launch localisation (section 12).
6. **Terminal 3:** open RViz2 (Fixed Frame `map`); add the Map display (Transient Local), a LaserScan display and, if available, the particle-cloud display.
7. **Prediction:** before giving an initial pose, what do you expect the scan and the particles to look like? (Answer: the scan will not line up with the map and there is no clear pose.)
8. Use *2D Pose Estimate* to give the robot's position: the map origin, facing +x (section 12).
9. **Terminal 4:** drive the robot gently for a few metres with `keyboard_drive` and watch the particles and scan.
10. **Terminal 5:** run the verification checks (section 13), including the ground-truth comparison.
11. Deliberately give a wrong initial pose (for example 2 m away), observe the symptoms, then correct it.

**Expected observations and verification.** Both lifecycle nodes are active; `map → odom` exists; after the initial pose and some movement the scan lines up with the map walls and the pose estimate is stable.

> **No result is claimed here.** The author has not run AMCL or the localisation launch file; the table of observations describes what a correctly working system is expected to show.

---

## 16. The complete workflow

```text
  explore (teleoperation)  ──►  SLAM Toolbox builds the live map      (units 2 and 3)
          │
          ▼
  save with map_saver_cli  ──►  lab_v1.pgm + lab_v1.yaml    (unit 4)
          │
          ▼
  load with map_server, inspect /map and /scan                        (unit 5)
          │
          ▼
  diagnose map quality; remap if needed                               (this unit, part A)
          │
          ▼
  localise with AMCL in the saved map                                 (this unit, part B)
```

Only the first step **builds** a map; the later steps **use** it.

## 17. Troubleshooting summary

| Area | First thing to check |
|---|---|
| bad map | speed, coverage, loop closure, then the three cause families |
| no localisation | initial pose, scan topic and frame, lifecycle state, duplicate `map → odom` |
| transform errors | `view_frames`, frame names in the parameter files, `use_sim_time` |

## 18. Common mistakes

- Treating AMCL as a way to create a map: it localises in an existing map.
- Running SLAM Toolbox and AMCL together, so that two nodes publish `map → odom`.
- Starting a separate map server in addition to the localisation launch file.
- Forgetting to give the initial pose, or giving the wrong heading.
- Confusing the Gazebo world frame with the map frame: the map's origin is the robot's starting pose, not the world origin.
- Leaving the default `base_frame_id` (for example `base_footprint`) when the robot uses `base_link`.
- Blaming SLAM Toolbox settings for a problem that is really a transform or timing error.

## 19. Recap

- A good map has thin, closed, straight walls, consistent geometry and complete coverage; problems fall into sensor, odometry, transform/timing and driving/environment families.
- Diagnose in order: scan data, stationary stability, odometry, transform tree, time, SLAM settings, driving. The decay-time test with Fixed Frame `odom` separates odometry problems from the rest.
- **Localisation** estimates the pose in a **known** map; **AMCL** does this with a particle filter using the map, the scan, odometry and the transforms, and publishes the pose and `map → odom`.
- AMCL needs a valid saved map, a suitable scan, odometry and transforms, no competing `map → odom` publisher, and an initial pose.
- SLAM Toolbox **maps**; AMCL **localises**; the complete workflow is map, save, load, diagnose, localise.

## 20. Knowledge check

1. Name three characteristics of a useful map.
2. What are the three families of causes of mapping problems?
3. How does the decay-time test help to separate odometry problems from SLAM problems?
4. What question does localisation answer, and what does it need that SLAM does not?
5. Describe the predict, weigh and resample steps of a particle filter in one sentence each.
6. Why must SLAM Toolbox be stopped before AMCL is started?
7. Does AMCL create or modify the map? Explain.

**Answers.** (1) for example thin closed walls, straight corridors where the world is straight, complete coverage, clean boundaries; (2) sensor data, odometry, and transforms/timing (plus driving and environment); (3) if scans stay aligned in the `odom` frame while driving, odometry and transforms are consistent, so the fault lies elsewhere; if they smear, odometry or transforms are suspect; (4) "where am I in this map?"; it needs an existing map; (5) predict: move every particle by the odometry plus noise; weigh: give high weight to particles whose expected scan matches the map; resample: drop low-weight particles and duplicate good ones; (6) both would publish `map → odom` (and SLAM Toolbox would also publish `/map`), conflicting; (7) no: AMCL only reads the map and estimates the pose in it.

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

