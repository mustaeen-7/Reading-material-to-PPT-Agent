# Understanding the SLAM Problem

## Learning objectives

After working through this reading you will be able to:

- explain what **Simultaneous Localization and Mapping (SLAM)** means and why a mobile robot needs it;
- describe the relationship between the robot's **pose**, its **sensor observations** and the **map**;
- distinguish **mapping**, **localisation** and **SLAM**;
- explain how **LiDAR scans** contribute to a 2D **occupancy-grid** map;
- describe the roles of **odometry** and **coordinate frames** in mapping;
- recognise the topics `/scan`, `/map` and `/tf` (and `/odom`) at a conceptual level;
- name typical causes of **drift**, uncertainty and inconsistent maps;
- describe, in outline, how a robot explores an unknown environment while building a map.

## Prerequisites and assumptions

This unit is mostly conceptual. A running simulated robot is needed only for the short inspection activity at the end.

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

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, file names and thresholds are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

Mathematics is kept introductory: you will meet poses, simple geometry and one small drift calculation, but no probability theory and no SLAM algorithm derivations.

---

## 1. A robot in an unknown building

Imagine a delivery robot that has been placed in the corridor of a building it has never seen. It has a 2D LiDAR (a sensor that measures distances to nearby surfaces in a plane) and wheel odometry (an estimate of how far its wheels have turned). Nobody has given it a floor plan, and satellite positioning (GPS) is typically unreliable indoors. To do useful work, such as going to a particular room, the robot needs two things:

1. a **map** of the building, so that "the room at the end of the corridor" means something;
2. its own **position in that map**, so that it knows where it is relative to the room.

Here is the difficulty. To **draw** the map, the robot must know where it is when it makes each measurement (a wall seen 2 m ahead is drawn in different places depending on where the robot stands). To **know where it is**, the robot would like a map to compare its measurements against. Each needs the other. Solving both at the same time is called **Simultaneous Localization and Mapping**, or **SLAM**.

**In this module** the robot is the `scout` from the robot simulation module: a differential-drive robot with a 2D LiDAR, exploring the 8 m × 6 m lab in Gazebo. The lab has outer walls, a dividing wall with a doorway, a corridor, pillars and a barrel, all of which the robot will have to discover on its own. Its starting position is the origin of the map it builds.

## 2. Mapping, localisation and SLAM

| Task | The robot already has | It estimates | Typical situation |
|---|---|---|---|
| **Mapping** | its position (somehow known) | the map | a surveyed, instrumented environment |
| **Localisation** | a map | its own position in that map | a robot driving around a known building |
| **SLAM** | neither | both, together | a robot exploring a new place |

This module follows the natural order of work with a robot: first **SLAM** builds a map of an unknown place; the map is **saved**; later the saved map is **loaded**; and a **localisation** method (AMCL, introduced in the last unit) finds the robot's position in that known map. Keep the three terms apart. In particular, localisation does **not** create a map; it needs one.

## 3. Pose, observations and the map

Three ideas appear in every SLAM system.

**Pose.** A robot's pose on a flat floor is its position and heading: `(x, y, θ)`, with x and y in metres and the heading θ in radians (see the earlier reading on coordinate frames and transforms). The pose is always expressed **in some frame**, for example "the pose of the robot in the map frame".

**Observations.** What the sensors measure at one moment. For a 2D LiDAR, one observation is a **scan**: a list of distances, one for each of many directions around the sensor.

**The map.** A model of the environment built from many observations taken at different poses. In this module the map is a **2D occupancy grid** (next section).

The relationship, in words: *the map is built by placing each observation into the world at the robot's pose when it was taken; the pose is estimated by comparing the latest observation with what has already been mapped, together with odometry.* A small error in either one makes the other worse, which is why SLAM is treated as one problem.

```text
                 odometry (how far did I move?)
                          |
                          v
   pose estimate  <----->  scan matching  <-----  new LiDAR scan
        |                       |
        v                       v
   place the scan into the map at that pose  --->  updated map
```

---

## 4. The 2D occupancy grid

An **occupancy grid** divides the floor plan into small square **cells**. Each cell stores what the robot believes about that patch of floor:

| Value in the ROS message | Meaning |
|---|---|
| `-1` | **unknown**: not observed yet |
| `0` | **free**: believed empty (the robot can drive there) |
| `100` | **occupied**: believed to contain an obstacle such as a wall |
| values in between | an occupancy probability scale from 0 to 100 |

Two properties describe the grid: its **resolution** (the side length of a cell in metres, for example 0.05 m = 5 cm) and its **origin** (the position of the grid in the map frame). A grid that is 200 cells wide at 0.05 m/cell is 10 m wide. The data type used by ROS is `nav_msgs/msg/OccupancyGrid`, published on the topic `/map`.

### How a LiDAR scan fills the grid

A 2D LiDAR fires beams in many directions and measures the distance at which each beam hits something.

- The cells the beam **passes through** are **free**.
- The cell where the beam **ends** is **occupied** (when the beam hit something within the sensor's range).
- Cells beyond the end of the beam are **not changed**: the robot cannot see through the wall.

**Worked example.** A LiDAR is mounted at the robot's centre. One beam points 30° to the left of straight ahead and measures a distance of 2.0 m. In the sensor frame the beam's end point is:

```text
x = 2.0 · cos 30° = 1.73 m      y = 2.0 · sin 30° = 1.00 m
```

If the robot is at (1.0, 1.0) in the map and faces along the map's x axis (heading 0), that wall point is at (2.73, 2.00) in the map, so the cell containing that point is marked occupied and the cells along the beam are marked free. Repeating this for hundreds of beams and for many robot poses fills in the walls of a room.

This calculation only works if the robot's pose is known. When the pose estimate is wrong, the wall point is placed in the wrong cell, and the map contains **duplicated or warped walls**.

---

## 5. Odometry and coordinate frames

**Odometry** estimates the robot's motion from its own motion sensors, typically wheel encoders (and sometimes an inertial sensor). It is available at a high rate and is smooth, but its errors **accumulate**: wheels slip, wheel diameters are not exactly known, and a small error in heading grows into a large position error over distance.

ROS organises the poses involved in mapping into a chain of coordinate frames (REP 105):

```text
map  ──►  odom  ──►  base_link  ──►  laser (LiDAR) frame
```

| Frame | Meaning | Who normally provides the transform |
|---|---|---|
| `map` | a fixed world frame for the map | SLAM (`map → odom`) |
| `odom` | a smooth, continuous frame that **drifts** over time | the robot's odometry (`odom → base_link`) |
| `base_link` | attached to the robot body | the robot's odometry source |
| laser frame | the LiDAR's own frame | the robot description (`base_link → laser`) |

The key idea: odometry gives a smooth but drifting estimate of where the robot is in `odom`. SLAM compares scans with the map, works out how far the odometry has drifted, and publishes the correction as the transform `map → odom`. The robot's pose in the map is then the combination of `map → odom` and `odom → base_link`. Frame names differ between robots (some use `base_footprint`), so always check yours. In the simulation used here (Module 3) the frames are `odom`, `base_link` and `lidar_link`; the robot has no `base_footprint`, and the `map` frame does **not exist** until a SLAM or localisation node publishes it.

### The topics you will meet

| Topic | Message type | Contents |
|---|---|---|
| `/scan` | `sensor_msgs/msg/LaserScan` | one LiDAR scan: angles and distances |
| `/odom` | `nav_msgs/msg/Odometry` | the odometry pose and velocity estimate |
| `/tf`, `/tf_static` | `tf2_msgs/msg/TFMessage` | transforms between frames |
| `/map` | `nav_msgs/msg/OccupancyGrid` | the occupancy grid produced by SLAM |

You will inspect each of them in this unit's activity and use them throughout the module.

---

## 6. Why maps go wrong: uncertainty, drift and inconsistency

Real SLAM is not perfect. Typical causes of mapping problems:

| Cause | What happens | Typical map symptom |
|---|---|---|
| **Wheel slip or odometry drift** | the pose estimate gradually departs from reality | walls drawn twice, offset from each other |
| **Heading errors** | small angle errors grow with distance | long corridors bend or fan out |
| **Fast or abrupt movement** | scans taken at very different poses are hard to match | blurred, smeared or jumping walls |
| **Too little structure** | long smooth corridors or empty open areas give the scan little to match | the robot seems to "slide" along the corridor; the map is shortened or stretched |
| **Sensor limits** | out-of-range or noisy readings | missing walls, speckled boundaries |
| **Moving objects** | people or doors change between scans | ghost obstacles |
| **Timing and transform problems** | scans and odometry are not aligned in time or frame | unstable or rotating maps |

**A small drift calculation.** Suppose odometry has a constant heading error of 1° while the robot drives straight for 10 m. The sideways position error is about

```text
10 m · sin(1°) = 0.17 m        (and 10 m · sin(2°) = 0.35 m for a 2° error)
```

A 17 cm error is already larger than three 5 cm cells. Without a correction, a wall seen at the start and at the end of the corridor would be drawn in two different places. **Loop closure**, recognising that the robot has returned to a place it has seen before and correcting the accumulated error, is one of the ways SLAM systems reduce such errors.

---

## 7. How a robot explores: a conceptual workflow

```text
 1. Start in an unknown place. The map is entirely "unknown".
 2. Take a LiDAR scan and add it to the map at the starting pose.
 3. Move a short distance (the pose changes; odometry provides a first estimate).
 4. Take a new scan.
 5. Match the new scan against the existing map to correct the pose estimate.
 6. Add the scan to the map at the corrected pose; the mapped area grows.
 7. Keep moving into unexplored places; when returning to a known place,
    use it to correct accumulated error (loop closure).
 8. Stop when the whole area is covered; save the map.
```

The robot's *movement* decides what it can map: places it never sees remain unknown. Moving slowly and smoothly, covering all areas and returning to known places all improve the map. The next units turn this workflow into practice with SLAM Toolbox.

---

## 8. Practical activity: inspect the sensor pipeline of the simulated robot and reason about the map

**Purpose.** To connect the concepts above to the real topics of the Module 3 `scout` robot, and to practise the reasoning used in mapping.

**Prerequisites.** The Module 3 environment from the prerequisites section (Gazebo Classic 11, the `amr_sim` package built, every terminal sourced). SLAM Toolbox is **not** needed yet.

### Part A: start the simulation and inspect the topics (about 10 minutes)

**Terminal 1** — the simulation:

```bash
ros2 launch amr_sim bringup.launch.py
```

Wait until the Gazebo window shows the lab and the robot.

**Terminal 2** (sourced as in the prerequisites) — the inspection:

```bash
ros2 topic list -t
ros2 topic info /scan -v
ros2 interface show sensor_msgs/msg/LaserScan
ros2 topic echo /scan --once --no-arr
ros2 topic hz /scan
ros2 topic hz /odom
ros2 topic echo /odom --once
ros2 run tf2_ros tf2_echo odom base_link
ros2 run tf2_ros tf2_echo base_link lidar_link
ros2 run tf2_tools view_frames
```

What each command does:

- `ros2 topic list -t` lists the topics with their message types. Look for the `LaserScan` topic (`/scan`), the `Odometry` topics (`/odom` and `/ground_truth`) and `/clock`.
- `ros2 topic info -v` shows the type, the publishers and subscribers, and the QoS settings.
- `ros2 interface show` prints the fields of the message type.
- `ros2 topic echo --once --no-arr` prints one message without the long arrays.
- `ros2 topic hz` measures the publishing rate (stop with Ctrl+C).
- `tf2_echo odom base_link` prints the odometry transform; `tf2_echo base_link lidar_link` prints the fixed transform to the LiDAR.
- `view_frames` writes a PDF of the whole transform tree to the current directory (the file name contains `frames`).

**What the Module 3 materials say you should find** (an expectation: these commands have not been run by the author of this module):

| Check | Expected |
|---|---|
| `/scan` | type `sensor_msgs/msg/LaserScan`, one publisher (the `scout_lidar` plugin), about 10 Hz, `frame_id: lidar_link`, 360 beams from −π to +π, `range_min` 0.12 and `range_max` 8.0 |
| `/odom` | type `nav_msgs/msg/Odometry`, about 50 Hz, `frame_id: odom`, `child_frame_id: base_link` |
| `tf2_echo odom base_link` | a transform that changes when the robot moves (it starts at zero at the spawn) |
| `tf2_echo base_link lidar_link` | translation about `[0.080, 0.000, 0.080]` and no rotation |
| frame tree | `odom → base_link → { left_wheel, right_wheel, caster_wheel, lidar_link, imu_link, camera_link → camera_optical_link }`, and **no `map` frame** |

**Example of the useful scan fields** (illustrative):

```text
header:
  frame_id: lidar_link
angle_min: -3.14159
angle_max: 3.14159
angle_increment: 0.0175
range_min: 0.12
range_max: 8.0
```

Record: the scan topic, rate and frame; the odometry topic and frame names; the frames that exist and the one that does not (`map`).

### Part B: reasoning exercises (on paper)

1. **Classify cells.** Draw a 6 × 6 grid. A wall runs along the top row. A LiDAR at the bottom centre sends beams straight up and to the sides. Mark each cell free, occupied or unknown.
2. **Beam geometry.** A beam at 45° to the left measures 3.0 m. Find the end point in the sensor frame, and in the map if the robot is at (2.0, 0.5) with heading 0.
3. **What should the LiDAR see in the lab?** The `scout` spawns at (−3.0, 0.5) in the Gazebo world, facing +x, and its LiDAR is 0.08 m ahead of `base_link`, so at (−2.92, 0.5). Using the lab layout (outer walls with inner faces at x = ±4 and y = ±3; the dividing wall at x = 0, which is 0.1 m thick and solid for y from −3.0 to 1.0; a barrel of radius 0.25 m centred at (−3.0, −1.8)), predict the range of the beams pointing **ahead**, to the **left**, **behind** and to the **right**.
4. **Drift.** The robot drives 20 m with a heading error of 0.5°. About how large is the sideways error? In the Module 3 materials you measured how far `/odom` departs from `/ground_truth` with `ros2 run amr_sim odom_vs_truth`; this is the drift SLAM has to correct.

**Answers.** (2) `(3.0 cos 45°, 3.0 sin 45°) ≈ (2.12, 2.12)` in the sensor frame, so `(4.12, 2.62)` in the map; (3) ahead: the face of the dividing wall at x = −0.05, so about `−0.05 − (−2.92) = 2.87 m`; left: the north wall at y = 3.0, so `3.0 − 0.5 = 2.5 m`; behind: the west wall at x = −4.0, so `−2.92 − (−4.0) = 1.08 m`; right: the top of the barrel at `y ≈ −1.8 + √(0.25² − 0.08²) ≈ −1.56`, so about `0.5 − (−1.56) = 2.06 m` (not the south wall at 3.5 m); (4) `20 · sin 0.5° ≈ 0.17 m`. The values in (3) are **computed from the Module 3 layout**; compare them with `ros2 topic echo /scan --once` if you wish (beam 0 points ahead, and beams are 1° apart).

### Expected observations and verification

- A `LaserScan` topic is publishing at a steady rate with a frame that matches a robot link (`lidar_link`).
- Odometry is publishing and `tf2_echo odom base_link` changes when the robot moves.
- You can state which transform is missing for mapping (`map → odom`) and why: nothing has created a map yet.

---

## 9. Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| no `LaserScan` topic in the list | the simulator or LiDAR is not running | start the simulated robot; `ros2 node list` |
| `ros2 topic echo` prints nothing | the topic has no publisher, or a different domain/terminal setup | `ros2 topic info`; source ROS2; check `ROS_DOMAIN_ID` |
| `tf2_echo` reports a missing transform | the robot does not publish `odom → base_link` (or the names differ) | `ros2 run tf2_tools view_frames`; use the robot's frame names |
| the scan rate is very low or irregular | simulation is running slowly | check simulator load and real-time factor (`gz stats`); `gui:=false` lowers the load |
| `ros2 topic list` shows no `/scan` | the robot was not spawned, or the LiDAR block is missing | check the Gazebo window and the Module 3 LiDAR step; relaunch `bringup.launch.py` |
| `tf2_echo` complains about extrapolation or old messages | a node started by hand is not using simulated time | add `--ros-args -p use_sim_time:=true` |

## 10. Common mistakes

- Assuming that the topics and frames are named `/scan`, `/odom` and `base_link` without checking.
- Confusing **localisation** with **SLAM**: localisation needs an existing map, SLAM builds one.
- Expecting a perfect map from fast, careless driving.
- Thinking that odometry alone is a good enough map: it drifts.

## 11. Recap

- SLAM estimates the robot's pose **and** builds the map at the same time, because each needs the other.
- Mapping assumes a known pose; localisation assumes a known map; SLAM assumes neither.
- A 2D occupancy grid stores free, occupied and unknown cells; LiDAR beams mark cells along the beam free and the end cell occupied.
- Odometry is smooth but drifts; SLAM publishes the correction as `map → odom`.
- Drift, fast motion, featureless places, sensor limits and timing/transform errors cause bad maps.
- Exploration covers the area slowly and returns to known places so that errors can be corrected.

## 12. Knowledge check

1. Why can a robot not simply "draw the map" first and "find its position" afterwards?
2. What is the difference between mapping, localisation and SLAM?
3. What do the values `-1`, `0` and `100` mean in an occupancy grid?
4. Which cells does a LiDAR beam mark free, and which does it mark occupied?
5. Which transform does SLAM publish, and what does it correct?
6. Give two causes of a map with duplicated walls.

**Answers.** (1) each depends on the other: the map needs the pose and the pose estimate needs the map; (2) mapping: pose known, map unknown; localisation: map known, pose unknown; SLAM: both unknown; (3) unknown, free, occupied; (4) cells along the beam are free and the end cell is occupied; (5) `map → odom`, the accumulated odometry drift; (6) for example wheel slip or odometry drift, heading error, fast or abrupt movement, timing problems.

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

