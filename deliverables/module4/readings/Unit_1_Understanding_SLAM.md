# Understanding SLAM

## Learning objectives

After working through this reading you will be able to:

- explain what **Simultaneous Localization and Mapping (SLAM)** means and why a mobile robot needs it;
- describe the relationship between the robot's **pose**, its **sensor observations** and the **map**;
- distinguish **mapping**, **localisation** and **SLAM**;
- explain how **LiDAR scans** contribute to a 2D **occupancy-grid** map;
- describe the roles of **odometry** and **coordinate frames** in mapping;
- recognise the topics `/scan`, `/map` and `/tf` (and `/odom`) at a conceptual level;
- explain where **drift** and uncertainty come from, and what **map artifacts** such as a doubled wall can tell you;
- describe, in outline, how a robot explores an unknown environment while building a map.

## Prerequisites and assumptions

This unit is mostly conceptual. A running simulated robot is needed only for the short inspection activity at the end.

**Supplementary setup reminder.** A **terminal** is where you type commands for the **shell**, the program that reads them. The `amr_sim` **package** groups the simulation files and is built in the Module 3 **workspace**, the folder used to build and install the course software. Complete the Module 3 `colcon build` before this activity. To **source** a setup file is to load its settings into the current shell. The workspace's `install/setup.bash` makes the built course package available alongside ROS 2. Run the setup commands below in each terminal you use, not just the one that starts Gazebo.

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

## 1. A robot in an unfamiliar building

Imagine a delivery robot that has been placed in the corridor of a building it has never seen. It has a 2D LiDAR (a sensor that measures distances to nearby surfaces in a plane). It also estimates how its position and facing direction change from measurements of its wheel turns. This motion estimate is called **wheel odometry**. Nobody has given it a floor plan, and satellite positioning (GPS) is typically unreliable indoors. To do useful work, such as going to a particular room, the robot needs two things:

1. a **map** of the building, so that "the room at the end of the corridor" means something;
2. its own **position and facing direction in that map**, together called its **pose**, so that it knows where it is and which way it is pointing.

**What can the robot know? A wall two metres ahead.** Suppose the robot's LiDAR measures a wall 2 m straight ahead. The LiDAR gives a distance *relative to the robot*. What else does the robot need before it can put that wall on a map? Think about it before reading on. It needs to know **where it was** when it took the measurement and **which way it was pointing**. If you leave out the facing direction, imagine the robot turning on the spot: a wall that is still 2 m straight ahead would now be marked somewhere else on the map. The same distance fits many different wall locations.

**Example: one reading, three poses.** In this illustrative example the LiDAR sits at the robot's centre, positions are in metres in a fixed map frame, and the robot measures the same reading each time: a wall 2.0 m straight ahead. A pose is written `(x, y, θ)`, position plus heading (Section 3 explains the notation).

| Robot pose `(x, y, θ)` | Where the wall mark goes on the map |
|---|---|
| original: `(1.0, 1.0, 0)` | `(1.0 + 2.0, 1.0)` = `(3.0, 1.0)` |
| moved 1 m along x: `(2.0, 1.0, 0)` | `(2.0 + 2.0, 1.0)` = `(4.0, 1.0)` |
| turned 30° (about 0.52 rad) to the left: `(1.0, 1.0, 30°)` | `(1.0 + 2.0 · cos 30°, 1.0 + 2.0 · sin 30°)` ≈ `(2.73, 2.00)` |

The sensor reading is identical in all three rows; only the pose changes, and so does the wall mark. (Section 4 works through the same `(2.73, 2.00)` point in detail.)

How do the map and the pose fit together? To **draw** the map, the robot needs its pose when it makes each measurement. A wall seen 2 m ahead is drawn in different places if the robot moves or turns. To **estimate its pose**, the robot would like a map to compare its measurements against. Each needs the other, so the two are worked out together. Estimating both at the same time is called **Simultaneous Localization and Mapping**, or **SLAM**.

**In this module** the robot is the `scout` from the robot simulation module: a differential-drive robot with a 2D LiDAR, exploring the 8 m × 6 m lab in Gazebo. The lab has outer walls, a dividing wall with a doorway, a corridor, pillars and a barrel, all of which the robot will have to discover on its own. Its starting position is the origin of the map it builds.

## 2. Mapping, localisation and SLAM

| Task | The robot already has | It estimates | Typical situation |
|---|---|---|---|
| **Mapping** | its pose (somehow known) | the map | a surveyed, instrumented environment |
| **Localisation** | a map | its own pose in that map | a robot driving around a known building |
| **SLAM** | neither | both, together | a robot exploring a new place |

This module follows the natural order of work with a robot: first **SLAM** builds a map of an unknown place; the map is **saved**; later the saved map is **loaded**; and a **localisation** method (AMCL, introduced in the last unit) estimates the robot's pose in that known map. Keep the three terms apart. In particular, localisation does **not** create a map; it needs one.

**Telling the three apart.** A reliable way to classify a task is to ask two questions: *what is the robot given?* and *what must it estimate?* Whether the robot happens to be moving does not decide it. An **estimate** here means what the robot can infer from its measurements; it is a best judgement, not a guarantee. A known map helps the robot check its pose; a known pose helps it place a reading. With neither given, the two estimates support each other, and that is SLAM.

**Example: same robot, same lab, three visits.** Picture the `scout` seeing the same wall in the Module 3 lab on three different visits, with only the starting information changed:

- On the first visit someone tells it its exact pose at every moment, but it has no map. It must estimate the map: this is **mapping**.
- On the second visit it is given the lab map but not its pose. It uses the map as evidence, without rebuilding it, and estimates its position and heading within it: this is **localisation**.
- On the third visit it is given neither. It must estimate its pose and the map together: this is **SLAM**.

## 3. Pose, observations and the map

Three ideas appear in every SLAM system.

**Pose.** A robot's pose on a flat floor is its position and heading: `(x, y, θ)`, with x and y in metres and the heading θ in radians (see the earlier reading on coordinate frames and transforms). The pose is always expressed **in some frame**, for example "the pose of the robot in the map frame".

**Observations.** What the sensors measure at one moment. For a 2D LiDAR, one observation is a **scan**: a list of distances, one for each of many directions around the sensor. A helpful comparison is one glance around a room: a single glance tells you what is visible from where you stand at that moment, but not the whole floor plan.

**The map.** A model of the environment built from many observations taken at different poses. In this module the map is a **2D occupancy grid** (next section).

**Supplementary explanation.** The 2 m reading in the corridor example is one distance along one beam direction. The whole scan brings together measurements in many directions from the LiDAR; it only describes what the sensor could see from there. To build a map, the robot places scans taken at different poses into a common reference.

At the start there is no earlier scan in the map to compare with, so place the first scan at the starting pose. After the robot moves, odometry gives a first guess at the new pose. (Recall from Module 3 that a wheel encoder measures how far each wheel turns, and that the motion estimate built from these wheel turns is called odometry. It is rather like counting your steps to guess how far you have walked. Note that wheel motion tells the robot how its position and heading have changed; it does not measure the distance to any wall.) The robot compares the new scan with what it has already mapped: a wall it has already seen gives the new scan something to line up with. This comparison, called **scan matching**, can refine the pose before the robot places the scan in the map.

```text
First pose guess from odometry ─┐
New LiDAR scan ─────────────────┼─► Compare scan with map and refine pose
Current map ◄─────────────────┐ │                    │
    └─────────────────────────┼─┘                    ▼
                              │           Place scan at refined pose
                              │                      │
                              └─────────────── Updated map
                                          (for the next comparison)
```

Reading the diagram as four repeating steps:

1. **First pose guess.** Use odometry to guess the new pose.
2. **Refine the pose.** Compare the new scan with the current map (scan matching).
3. **Place the scan.** Draw the scan into the map using the refined pose.
4. **Update the map.** The new marks become part of the map, which is then the reference for step 2 on the next pass.

The quality of each estimate feeds the other. If the pose guess stays off, a wall can be drawn away from its true position, and later comparisons have a less accurate map to line up with. A better pose helps place observations, and a better map helps refine later poses. That is why SLAM treats the two estimates as one joint task.

---

## 4. The 2D occupancy grid

An **occupancy grid** divides the floor plan into small square **cells**. Each cell stores what the robot believes about that patch of floor:

| Value in the ROS message | Meaning |
|---|---|
| `-1` | **unknown**: not observed yet |
| `0` | **free**: believed empty |
| `100` | **occupied**: believed to contain an obstacle such as a wall |
| values in between | an occupancy probability scale from 0 to 100 |

Think of the grid as a record of **what the robot knows about each patch of floor**, not as a photograph of the room. In particular, *unknown* is not the same as *free*: a cell marked `-1` simply has no evidence yet, and it is not evidence of empty floor.

Two properties describe the grid: its **resolution** (the side length of a cell in metres, for example 0.05 m = 5 cm) and its **origin** (the position of the grid in the map frame). A grid that is 200 cells wide at 0.05 m/cell is 10 m wide. The data type used by ROS is `nav_msgs/msg/OccupancyGrid`, published on the topic `/map`.

### How a LiDAR scan fills the grid

A 2D LiDAR fires beams in many directions and measures the distance at which each beam hits something.

For a beam that hits an obstacle within the sensor's valid range, use this introductory rule:

- Mark the cells the beam **passes through before the hit** as **free**.
- Mark the cell containing the **hit** as **occupied**.
- Leave cells beyond the hit **unchanged**. If they were unknown before the beam, they stay unknown: the robot cannot see through the wall.

Why do the cells beyond the hit stay unchanged rather than becoming free? The beam stops at the wall, so it supplies no evidence about what lies on the far side. If the cells behind the wall were unknown before this beam, they remain unknown afterwards. A beam therefore divides its line into three regions: **before the hit → free (0)**, **at the hit → occupied (100)**, **beyond the hit → unchanged (still −1 if it was unknown)**.

This rule describes one valid hit. It does not tell us how to handle a missing return or combine scans that disagree.

**Worked example.** A LiDAR is mounted at the robot's centre. One beam points 30° to the left of straight ahead and measures a distance of 2.0 m. In the sensor frame the beam's end point is:

```text
x = 2.0 · cos 30° = 1.73 m      y = 2.0 · sin 30° = 1.00 m
```

If the robot is at (1.0, 1.0) in the map and faces along the map's x axis (heading 0), that wall point is at

```text
map point = robot position + sensor-frame point = (1.0 + 1.73, 1.0 + 1.00) = (2.73, 2.00)
```

in the map, so the cell containing that point is marked occupied and the cells along the beam are marked free. Repeating this for hundreds of beams and for many robot poses fills in the walls of a room.

**Supplementary explanation.** In this example, distances are in metres, sensor +x points forward, sensor +y points left, and positive angles turn counter-clockwise from +x. At heading zero the sensor axes align with the map axes. We can add the coordinates directly because the sensor is centred and the axes align. The simulated `scout` has a forward LiDAR offset, so the centred calculation is a teaching example, not its mounting geometry.

This is the same map point as the "turned" robot in Section 1. There the robot turned 30° to the left and measured 2.0 m straight ahead; here the robot faces along x and the beam points 30° to the left. In both cases the beam travels 2.0 m at 30° from the map's x axis, starting from (1.0, 1.0), so it ends at the same place.

This calculation relies on knowing the robot's pose. If the pose estimate differs from the true pose, the wall point lands in a different cell from the one it belongs in, and the map can show **duplicated or warped walls** (Section 6 looks at what these map features can tell you).

---

## 5. Odometry and coordinate frames

**Odometry** estimates the robot's motion from its own motion sensors, typically wheel encoders (and sometimes an inertial sensor). It is available at a high rate and is smooth, but its errors **accumulate**: wheels slip, wheel diameters are not exactly known, and a small error in heading grows into a large position error over distance.

**Smooth motion estimates and drift.** Two different properties are worth separating here. *Smooth* means the estimate changes continuously from one pose to the next, without sudden jumps. It does not mean the estimate matches the real path. For example, when a wheel slips it can turn without moving the robot as far across the floor as the estimate assumes. Picture the true path and the odometry estimate starting from the same point: the estimate stays perfectly smooth, yet several small differences build up into a noticeable gap between the two paths. Error that accumulates over time in this way is called **drift**. Section 6 shows how large that gap can become.

ROS organises the poses involved in mapping into a chain of coordinate frames (REP 105):

```text
map  ──►  odom  ──►  base_link  ──►  laser (LiDAR) frame
```

| Frame | Meaning | Who normally provides the transform |
|---|---|---|
| `map` | a fixed world frame for the map | SLAM (`map → odom`) |
| `odom` | the local reference in which the robot's pose estimate changes smoothly but can drift over time | the robot's odometry (`odom → base_link`) |
| `base_link` | attached to the robot body | the robot's odometry source |
| laser frame | the LiDAR's own frame | the robot description (`base_link → laser`) |

The key idea: odometry gives a smooth but drifting estimate of where the robot is in `odom`. SLAM compares scans with the map, works out how far the odometry has drifted, and publishes the correction as the transform `map → odom`. The robot's pose in the map is then the combination of `map → odom` and `odom → base_link`. Frame names differ between robots (some use `base_footprint`), so always check yours. In the simulation used here (Module 3) the frames are `odom`, `base_link` and `lidar_link`; the robot has no `base_footprint`, and the `map` frame does **not exist** until a SLAM or localisation node publishes it.

**Three links, three jobs.** For the simulated `scout`, each link in the chain has a different job:

- `base_link → lidar_link` describes where the LiDAR is **fixed to the body**. It does not change, and `robot_state_publisher` provides it. (Unlike the centred teaching example in Section 4, the documented `scout` LiDAR is 0.08 m ahead of `base_link`.)
- `odom → base_link` is the **smooth local estimate** of the body's motion. It changes as the robot moves, it can drift, and the `scout_diff_drive` plugin provides it.
- `map → odom` is the **correction against the map**. It connects the smooth local estimate to the fixed map reference without replacing it. SLAM provides it, so it is expected to be absent while no SLAM or localisation node is running.

### The topics you will meet

**Supplementary reminder.** A **frame** is a spatial reference with an origin and axes. A **transform** describes how two frames are related. A **topic** is a named channel that carries messages; a **publisher** is a running component that sends messages on it. `odom` is a frame, but `/odom` is the channel carrying the odometry estimate. Similarly, `map` is a frame, but `/map` is the channel carrying the occupancy grid when one is produced. Seeing a topic in a list does not verify a frame or its links. The reverse also holds: seeing `map` in a frame tree does not show that `/map` is carrying messages.

**Example: following the odometry estimate.** Wheel motion is the *input*. The odometry estimate (a pose and a velocity) travels on the *topic* `/odom`. Inside each message, the *frame* `odom` names the coordinate reference that the pose is expressed in. In the same way, an occupancy grid travels on `/map` when one is produced, and it is expressed in the `map` frame, while LiDAR readings travel on `/scan` and are expressed in the `lidar_link` frame.

| Topic | Message type | Contents |
|---|---|---|
| `/scan` | `sensor_msgs/msg/LaserScan` | one LiDAR scan: angles and distances |
| `/odom` | `nav_msgs/msg/Odometry` | the odometry pose and velocity estimate |
| `/tf` | `tf2_msgs/msg/TFMessage` | transforms that can change, such as `odom → base_link` as `scout` moves |
| `/tf_static` | `tf2_msgs/msg/TFMessage` | fixed transforms, such as `base_link → lidar_link` for the mounted LiDAR |
| `/map` | `nav_msgs/msg/OccupancyGrid` | the occupancy grid produced by SLAM |

In this unit you will find the available topics, inspect one `/scan` message, and check how the local frames connect. A frame-tree check does not require reading the individual `/tf` or `/tf_static` messages. The activity does not run SLAM or produce a `/map` message; the following units use these topics to build and inspect a map.

---

## 6. Uncertainty, drift and what map artifacts can tell us

Every sensor measurement and every pose estimate carries some **uncertainty**: neither is exact. When different readings of the same place are drawn as if they came from different places, the map shows features that do not match the scene. Those features are useful clues about what happened while the map was built. The table links common sources of such differences to what you may see in the map:

| Source | What happens | What you may see in the map |
|---|---|---|
| **Wheel slip or odometry drift** | the pose estimate gradually departs from reality | walls drawn twice, offset from each other |
| **Heading errors** | small angle errors grow with distance | long corridors bend or fan out |
| **Fast or abrupt movement** | scans taken at very different poses are hard to match | blurred, smeared or jumping walls |
| **Few distinctive shapes** | long smooth corridors or empty open areas give the scan little to match | the robot seems to "slide" along the corridor; the map is shortened or stretched |
| **Sensor limits** | out-of-range or noisy readings | missing walls, speckled boundaries |
| **Moving objects** | people or doors change between scans | ghost obstacles |
| **Timing and transform alignment** | scans and odometry are not aligned in time or frame | unstable or rotating maps |

**Supplementary explanation.** A feature that does not faithfully represent the scene is a **map artifact**. A double wall is a clue, not a diagnosis: wheel slip and a heading error can both make scans of the same wall land in different places. The doubled trace alone does not tell you which occurred.

**Example: reading three map clues.** Picture three small sketches of the same stretch of wall:

- **A double wall**: two parallel traces where there is one wall. Wheel slip can shift a later scan by altering the motion estimate; a heading error can also put later scan marks away from the first trace. Either can produce this picture.
- **A smeared wall**: a thick, blurred band instead of a crisp line, the kind of trace listed above for fast or abrupt movement.
- **An obstacle mark that does not persist**: a mark that appears in some scans and not in others, as a person walking past or a door that moves would leave.

In each case, use the shape as a clue and then look for additional evidence, such as further views of places the robot has already seen, before settling on an explanation.

**A small drift calculation.** Suppose odometry has a constant heading error of 1° while the robot drives straight for 10 m. The sideways position error is about

```text
10 m · sin(1°) = 0.17 m        (and 10 m · sin(2°) = 0.35 m for a 2° error)
```

A 17 cm error is already larger than three 5 cm cells (three cells span 15 cm). For comparison, the same 1° error over 5 m gives `5 m · sin(1°) ≈ 0.09 m`, about 9 cm or just under two cells: for a fixed heading error, the sideways gap grows in proportion to the distance travelled. Notice that the LiDAR may measure the wall accurately; it is the pose estimate that shifts where the wall is plotted, by several cells. The direction of the heading error decides which side the gap appears on, not its size. Without a correction, a wall seen at the start and at the end of the corridor would be drawn in two different places. **Loop closure**, recognising that the robot has returned to a place it has seen before and correcting the accumulated error, is one of the ways SLAM systems reduce such errors.

---

## 7. Move, scan, match, revisit: how a robot explores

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

The robot's *movement* decides what it can map: places it never sees remain unknown. Moving slowly and smoothly, covering all areas and returning to known places all improve the map.

Two different things improve the map here, and it helps to keep them apart. **Coverage** (slow, smooth movement and more views of every area) fills in the unknown cells. A **recognised revisit** corrects accumulated error. For example, suppose the robot drives a loop around the lab and comes back to a feature it mapped at the start. Because of drift, the uncorrected estimate may put the robot somewhere different from where the matching view of that familiar feature suggests it is. Recognising the place gives SLAM a reference to pull the estimate back towards the known place: this is **loop closure**.

The next units turn this workflow into practice with SLAM Toolbox.

---

## 8. Practical activity: inspect the sensor pipeline of the simulated robot and reason about the map

**Purpose.** To connect the concepts above to the real topics of the Module 3 `scout` robot, and to practise the reasoning used in mapping.

**Prerequisites.** The Module 3 environment from the prerequisites section (Gazebo Classic 11, the `amr_sim` package built, every terminal sourced). SLAM Toolbox is **not** needed yet.

### Part A: start the simulation and inspect topics and frames

**Before you start, write down a prediction.** Will the frame tree of this simulation contain a `map` frame? Write yes or no and one reason. Keep this prediction separate from the observations you record later, so that you can compare the two at the end.

**Terminal 1** — the simulation. After the setup in *Prerequisites and assumptions*, start the simulation:

```bash
ros2 launch amr_sim bringup.launch.py
```

Leave Terminal 1 running. Wait until the Gazebo window shows the lab and `scout`. If the robot does not appear, check the Module 3 setup before proceeding.

**Terminal 2** — the inspection. Source this terminal as in the prerequisites. Run each command separately. Start by listing the topics. If `/scan` is missing, see *Section 9, Checking your setup* before trying to read it.

```bash
ros2 topic list -t
ros2 topic info /scan -v
ros2 interface show sensor_msgs/msg/LaserScan
ros2 topic echo /scan --once --no-arr
```

Check how often scan and odometry messages arrive, then read one odometry message. Stop each `hz` display with Ctrl+C before entering the next command.

```bash
ros2 topic hz /scan
ros2 topic hz /odom
ros2 topic echo /odom --once
```

Inspect the individual frame links, then capture the frame tree. Stop each `tf2_echo` display with Ctrl+C before entering the next command.

```bash
ros2 run tf2_ros tf2_echo odom base_link
ros2 run tf2_ros tf2_echo base_link lidar_link
ros2 run tf2_tools view_frames
```

**Verification note.** The supplied command checks used a substitute robot publisher with ROS 2 Humble in WSL, not the Module 3 `amr_sim` robot in Gazebo Classic. Those checks support the syntax and output format of the commands tested, not the course simulation's values or behaviour. Verify the following checks on your own course setup.

What each command does:

- `ros2 topic list -t` lists the topics with their message types. Look for the `LaserScan` topic (`/scan`), the `Odometry` topics (`/odom` and `/ground_truth`) and `/clock`.
- `ros2 topic info -v` shows the type, the publishers and subscribers, and the QoS settings.
- `ros2 interface show` prints the fields of the message type.
- The one-message scan command uses `--once` to stop after one message and `--no-arr` to summarise long lists of values (arrays) rather than print each entry. Look for `frame_id` in the header for the scan's spatial reference, and for `range_min` and `range_max` for its valid range in metres. The summary does not show the distance along each beam.
- The `hz` checks estimate how often messages arrive at the inspection tool, in messages per second (Hz). This is not necessarily the rate configured at the source. Each check keeps listening until you stop it with Ctrl+C.
- `tf2_echo odom base_link` prints the odometry transform; `tf2_echo base_link lidar_link` prints the fixed transform to the LiDAR.
- `view_frames` writes a PDF of the frame links it captured to the current directory (the file name contains `frames`). Open the PDF and look for `odom → base_link → lidar_link`. If `odom` is missing while the simulation is running, try the following command and inspect the new PDF:

  ```bash
  ros2 run tf2_tools view_frames --ros-args -p use_sim_time:=true
  ```

  This tells the inspection tool to use simulated time from `/clock`. The retry recovered the missing link with the substitute publisher in WSL; whether it is needed or helps in the course Gazebo simulation has not been verified. A missing link in either PDF is not, by itself, proof that the robot is not publishing it.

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

Record what you find: the scan topic, arrival rate, frame and range limits; the odometry topic and frame names; and the local links and whether `map` appears in the frame tree you inspected. Keep what you observed on your system separate from the documented expectations and the illustrative scan fields above.

For any check you could not complete, write **not checked**. If you cannot generate or open the frame-tree PDF, keep the topic, message and individual-link observations you did make. Neither a frame name in a scan nor an individual transform check tells you whether `map` appears in the tree.

Keep two phrases distinct in your record. **Expected absent** describes the documented expectation that this launch has no `map` frame. **Not checked** means you did not inspect a frame tree yourself. Record `map` as observed present or absent only for a tree you actually inspected; a documented expectation does not become an observation just because the PDF was unavailable. Finally, compare your record with the prediction you wrote at the start of Part A.

### Part B: reasoning exercises (on paper)

1. **Classify cells.** Draw a 6 × 6 grid with a wall along the top row. Start with all cells unknown. Draw a LiDAR near the bottom centre and trace beams up towards the wall, including beams angled to the sides. Draw the paths so you can see which cells they cross, and use only beams that hit the wall within range. Mark the cells free, occupied or unknown for the paths you drew. **Check your drawing:** mark cells crossed before a hit as free and cells containing a hit as occupied. Cells no beam reaches stay unknown. Your markings depend on the paths you drew.
2. **Beam geometry.** A beam at 45° to the left measures 3.0 m. Find the end point in the sensor frame, and in the map if the robot is at (2.0, 0.5) with heading 0.
3. **What should the LiDAR see in the lab?** The `scout` spawns at (−3.0, 0.5) in the Gazebo world, facing +x, and its LiDAR is 0.08 m ahead of `base_link`, so at (−2.92, 0.5). Using the lab layout (outer walls with inner faces at x = ±4 and y = ±3; the dividing wall at x = 0, which is 0.1 m thick and solid for y from −3.0 to 1.0; a barrel of radius 0.25 m centred at (−3.0, −1.8)), predict the range of the beams pointing **ahead**, to the **left**, **behind** and to the **right**.
4. **Drift.** The robot drives 20 m with a heading error of 0.5°. About how large is the sideways error? In the Module 3 materials you measured how far `/odom` departs from `/ground_truth` with `ros2 run amr_sim odom_vs_truth`; this is the drift SLAM has to correct.

**Answers.** (2) `(3.0 cos 45°, 3.0 sin 45°) ≈ (2.12, 2.12)` in the sensor frame, so `(4.12, 2.62)` in the map; (3) ahead: the face of the dividing wall at x = −0.05, so about `−0.05 − (−2.92) = 2.87 m`; left: the north wall at y = 3.0, so `3.0 − 0.5 = 2.5 m`; behind: the west wall at x = −4.0, so `−2.92 − (−4.0) = 1.08 m`; right: the top of the barrel at `y ≈ −1.8 + √(0.25² − 0.08²) ≈ −1.56`, so about `0.5 − (−1.56) = 2.06 m` (not the south wall at 3.5 m); (4) `20 · sin 0.5° ≈ 0.17 m`. The values in (3) are **computed from the Module 3 layout**. To compare them with the simulated robot at its starting pose, read one scan with the individual ranges visible:

```bash
ros2 topic echo /scan --once
```

**Supplementary indexing reminder.** The first distance, `ranges[0]`, corresponds to `angle_min`. Each successive entry adds one `angle_increment`, in radians. Zero is straight ahead along the sensor's +x axis; positive angles turn towards the left. A scan starting near −π therefore starts near the rear direction, not straight ahead. Use the angle fields from the scan you receive to find the entries closest to ahead, left, behind and right. Compare those ranges with your predictions rather than assuming fixed array positions or an exact one-degree spacing.

### Expected observations and verification

- Expect `/scan` to carry `LaserScan` messages at about 10 Hz, with `lidar_link` as the frame and 0.12 m and 8.0 m as the range limits. These are documented expectations to check on the course simulation.
- Expect `/odom` to carry the odometry estimate. If you inspect the `odom → base_link` transform while the robot moves, expect it to change. The frame-tree PDF shows the links captured, not how they change over time.
- Expect `odom → base_link → lidar_link` in the local chain. The `map` frame and `map → odom` link are expected to be absent because this launch starts no SLAM or localisation component to publish that link.

---

## 9. Checking your setup

If what you see differs from the expectations above, find the matching row: the first column is what you see, the second a likely reason, and the third what to check.

| If you see | Likely reason | What to check |
|---|---|---|
| no `LaserScan` topic in the list | the simulator or LiDAR is not running | start the simulated robot; `ros2 node list` |
| `ros2 topic echo` prints nothing | the topic has no publisher, or a different domain/terminal setup | `ros2 topic info`; source ROS2; check `ROS_DOMAIN_ID` |
| `tf2_echo` reports a missing transform | the robot does not publish `odom → base_link` (or the names differ) | `ros2 run tf2_tools view_frames`; use the robot's frame names |
| the scan rate is very low or irregular | simulation is running slowly | check simulator load and real-time factor (`gz stats`); `gui:=false` lowers the load |
| `ros2 topic list` shows no `/scan` | the robot was not spawned, or the LiDAR block is missing | check the Gazebo window and the Module 3 LiDAR step; relaunch `bringup.launch.py` |
| `tf2_echo` reports extrapolation or old messages | a node started by hand is not using simulated time | add `--ros-args -p use_sim_time:=true` |

## 10. Good habits to build

- Check the actual topic and frame names on your system rather than assuming they are `/scan`, `/odom` and `base_link`.
- Keep **localisation** and **SLAM** apart: localisation needs an existing map, SLAM builds one.
- Drive slowly and smoothly when mapping; fast, abrupt movement makes scans harder to match and blurs the map.
- Treat odometry as a smooth motion estimate, not as a map: it drifts, which is why SLAM adds the `map → odom` correction.

## 11. Recap

- SLAM estimates the robot's pose **and** builds the map at the same time, because each needs the other.
- Mapping assumes a known pose; localisation assumes a known map; SLAM assumes neither.
- A 2D occupancy grid stores free, occupied and unknown cells. For a LiDAR hit within range, the cells crossed before the hit are marked free, the hit cell is marked occupied, and cells beyond it stay unchanged.
- Odometry is smooth but drifts; SLAM publishes the correction as `map → odom`.
- Drift, fast motion, places with few distinctive shapes, sensor limits and timing/transform alignment all show up in the map as artifacts, such as doubled, bent or smeared walls. An artifact is a clue to investigate, not a diagnosis.
- Exploration covers the area slowly and returns to known places so that errors can be corrected.
- Putting it together: a wall reading starts as a distance from the sensor, becomes a mark on the grid once the pose is known, and later helps the robot check its pose when it sees that wall again.

## 12. Knowledge check

1. Why does a robot exploring a new place estimate the map and its position together, rather than "drawing the map" first and "finding its position" afterwards?
2. What is the difference between mapping, localisation and SLAM?
3. What do the values `-1`, `0` and `100` mean in an occupancy grid?
4. If a LiDAR beam hits a wall within the sensor's range, which cells does it mark free or occupied, and what happens to the cells beyond the hit?
5. Which transform does SLAM publish, and what does it correct?
6. A map shows the same wall drawn twice. Name two possible causes, and say whether the doubled wall alone tells you which one occurred.
7. The `scout` is given the Module 3 lab map but does not know its pose. Is its task mapping, localisation or SLAM? Explain what is given and what must be estimated.
8. Of the links `odom → base_link`, `base_link → lidar_link` and `map → odom`, what job does each do, and which is expected to be absent in the Part A launch?

**Answers.** (1) each depends on the other: the map needs the pose and the pose estimate needs the map; (2) mapping: pose known, map unknown; localisation: map known, pose unknown; SLAM: both unknown; (3) unknown, free, occupied; (4) for a hit within range, cells crossed before the hit are free, the hit cell is occupied, and cells beyond it stay unchanged because the beam supplies no evidence there; (5) `map → odom`, the accumulated odometry drift; (6) for example wheel slip or odometry drift, heading error, fast or abrupt movement, timing or transform alignment; no, the doubled wall alone does not tell you which one occurred, because wheel slip and a heading error can both place scans of the same wall in different places; (7) localisation: the map is given, and the robot estimates its position and heading within it without rebuilding the map; (8) `odom → base_link` is the smooth local estimate of the body's motion, which can drift; `base_link → lidar_link` is the fixed mounting of the LiDAR on the body; `map → odom` is the correction against the map, and it is the one expected to be absent because the Part A launch starts no SLAM or localisation component.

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

