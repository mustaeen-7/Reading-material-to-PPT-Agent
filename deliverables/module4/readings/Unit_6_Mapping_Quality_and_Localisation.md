# Mapping Quality and Localisation

## Learning objectives

After working through this reading you will be able to:

- describe the characteristics of a useful 2D occupancy-grid map;
- recognise and name common map symptoms: warped or duplicated walls, misaligned corridors, drift, missing walls or unexplored regions, noisy boundaries and unstable scan alignment;
- investigate the likely cause of a symptom using `/map`, `/scan`, odometry, TF and node information, and distinguish the three families of causes: **sensor data**, **odometry** and **transforms**;
- follow a systematic mapping-quality diagnosis workflow;
- explain what **localisation** means when a map already exists, and how **AMCL** estimates a pose with a particle-filter approach;
- contrast SLAM Toolbox mapping with AMCL-style localisation, and state the roles of the map, scan, odometry and transforms in localisation;
- list the preconditions for running AMCL, run an introductory AMCL workflow, and verify the output at a high level, choosing a first check when an observation differs from what you expect;
- summarise the complete workflow: mapping, saving, loading, quality diagnosis and localisation.

## Prerequisites and assumptions

**Supplementary refresher (Modules 1 and 2).** A **terminal** is where you enter commands. A **package** groups ROS2 code and related files; a **workspace** is the folder where you keep and build packages. To **source** a setup file is to load its settings into the current terminal. After building, source the workspace's `install/setup.bash` so that terminal can find the built packages as well as the base ROS2 installation. Do this in every terminal you use. A running ROS2 component is a **node**, a named stream of messages is a **topic**, and a **coordinate frame** is a reference for describing position and direction.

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
- The scout names and values come from the Module 3 materials. The validation record gives command syntax and output examples from ROS2 Humble on Ubuntu 22.04 in WSL2 with a substitute publisher, not from the `amr_sim` scout in Gazebo Classic. The substitute run used a starting pose in the parameter file; it did not check RViz2's *2D Pose Estimate* tool. It does not verify the packaged workflow end to end either. **Confirm the names and expected observations on your system.** Treat the terminal outputs and map observations here as examples or expectations to verify locally, not as results from the course simulation.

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

## Part A — Reading and diagnosing the map

### 1. Introduction and motivation

A map can be *saved* without being *useful*. A successful save tells you that the files were written; it does not tell you that the map represents the lab accurately. Think of a photograph: a saved photo can open normally and still be blurry. In the same way, a map file can load without any message and still show one physical wall as two parallel lines, or a straight corridor as a bend.

**Example (illustrative sketches, not measured maps).** Picture two sketches of the same lab corridor. In the first, each side of the corridor is a single wall trace. In the second, one side of the corridor appears as two parallel wall traces a short distance apart. Both files open in the same way, but only the first shows the corridor as it really is.

This matters because every program that uses the map later works with the wall positions the map shows, not with the wall positions you intended to record. This part teaches you to **read a map carefully**, to work out **why** it looks the way it does, and to separate three families of causes: the sensor data, the odometry and the transforms.

### 2. What a useful map looks like

**Supplementary reminder (Units 4 and 5).** An **occupancy grid** divides the floor plan into small squares. A square can represent occupied space, such as a wall; known free space; or unknown space, where occupancy has not been established. Unknown does not mean free. In the saved pair, the PGM is the map image and the YAML names that image and describes how to interpret it, including the scale of each square. The loaded grid on `/map` is the reference; the current readings on `/scan` come from the robot's distance sensor, the LiDAR.

**Supplementary analogy.** Picture the lab floor tiles, each marked as *wall*, *open space* or *not yet checked*. The occupancy grid does the same with its small squares: occupied means a wall, free means open space, and unknown means occupancy has not yet been established. As you read a map, look for thin, closed walls, clean edges, and explored space wherever you need the robot to work.

**Example: a doorway versus an unexplored patch.** The 0.9 m doorway in the lab's dividing wall should appear as a gap in the dark wall line, with free squares passing through it from one room into the next. An unexplored patch looks different: it is grey (unknown) rather than free. Grey space inside an area of the lab that you need to use is a reason to check coverage, because the robot has no information about that part of the room.

| Characteristic | What to look for |
|---|---|
| **Closed, thin walls** | each wall is one thin dark line, not two or a thick band |
| **Straight corridors and right angles** where the real environment has them | no bending or fanning |
| **Consistent geometry** | the outline closes when you return to the start; the size matches the real environment |
| **Complete coverage** | every area you need is explored; free space is bounded by walls |
| **Clean boundaries** | few isolated speckles; edges are not ragged |
| **Sensible unknown space** | unknown (grey) lies outside the explored area, not inside rooms |

#### Use the lab as a ruler

A neat-looking outline can still differ in size from the real lab, so compare the map with something independent of how tidy it looks: the known lab layout. Work through the map in this order:

1. **Shape.** Check the straight lines, right angles and outline closure that the real lab has.
2. **Size.** Match the right boundary to the right reference. The **inner wall faces** enclose the 8 m × 6 m interior. The **outer edges** include the wall thickness on both sides and correspond to about 8.2 m × 6.2 m. Always compare the same boundary on the map and in the reference.
3. **Rating.** For anything that looks unusual, such as a doubled wall, give a rating (good, doubtful or needs attention) and record one visible reason.
4. **The rest of the map.** Inspect shape, size, coverage, edges and unknown space against the list above.
5. **Measuring (optional).** Measure only on an actual saved map, not on a sketch.

**Worked numbers.** At 5 cm (0.05 m) per cell, the 8 m × 6 m interior is 8 ÷ 0.05 = 160 cells by 6 ÷ 0.05 = 120 cells, and the outer size of about 8.2 m × 6.2 m is about 164 × 124 cells. The 0.9 m doorway is 0.9 ÷ 0.05 = 18 cells wide. **Illustrative example:** if you counted the interior as 150 cells across instead of 160, that would be 150 × 0.05 = 7.5 m, about 0.5 m short of the 8 m interior. That difference is a reason to investigate further; on its own it does not tell you which cause produced it.

**Example of a rating.** One real wall shown as two separate traces earns a "needs attention" rating, with the visible reason "one wall appears as two traces". The rating records *what you see*; it does not yet prove a cause such as wheel slip. A cause and a test come next (sections 3 to 5). A map with no obvious concerns is also a valid conclusion when the checks support it.

### 3. Name what you see: map symptoms and where to look

A useful first step is to give each observation a name. Group what you see by what is visible, not by which component you suspect:

- **Shape:** bent walls, doubled walls, corridors that do not join.
- **Coverage and edges:** gaps, unexplored areas, ragged boundaries.
- **Over time:** the map slowly shifts or turns (**drift**), or scan marks jump to a new position over the map. Watching successive scan overlays helps you tell a gradual shift from a sudden jump.

**Example.** A corridor that should be straight appears bent in the saved map; separately, while watching RViz2, you see the scan points jump between positions. These are two different symptoms, and naming them separately keeps your later checks focused.

A symptom tells you **what to check**; it does not by itself identify the cause. The table links each symptom to typical causes and to the first things to check.

| Symptom in the map | Typical causes | First things to check |
|---|---|---|
| **Warped or bent walls**, a corridor that curves | heading drift in odometry; fast turns | odometry test (section 5); slow down; revisit places |
| **Duplicated walls** (two parallel lines) | accumulated drift not corrected; loop not closed; scan matching did not align successive scans | drive back through known places; check speed; check `do_loop_closing` |
| **Misaligned corridors**, parts that do not join | drift between visits; a long featureless corridor | more overlap; slower; add structure to the route |
| **Excessive drift** (shape slowly rotates or shifts) | odometry errors, wheel slip, time mismatch | odometry test; `use_sim_time`; transform checks |
| **Missing walls or unexplored regions** | not visited; range limit; sensor field of view; dark/transparent surfaces | revisit; compare `max_laser_range` with the sensor; check scan coverage |
| **Noisy or ragged boundaries** | sensor noise; moving objects; successive scans not lining up closely | check scan stability; remove moving objects; slow down |
| **Unstable or jumping scan alignment** | timing differences between nodes; two transform publishers; very fast motion | check TF tree and clocks; check for duplicates |

### 4. The three families of causes

Every scan that ends up in the map depends on three things: **what the LiDAR sees**, **how far the robot thinks it has moved**, and **where and when** each measurement is placed.

- **Sensor data** (what the LiDAR sees, on `/scan`): the LiDAR itself, or how its data reaches SLAM (range limits, noise, a frame name that does not match the robot, low rate, dropped messages).
- **Odometry** (the motion estimate from the wheels, on `/odom`): the robot's own motion estimate drifts away from the true motion (wheel slip, wheel parameters that do not match the robot, drift).
- **Transforms and timing** (where and when, linked by TF and the shared simulation clock): a frame link is missing, duplicated or does not match the robot description; time stamps disagree (for example `use_sim_time` set in some nodes but not others).

It helps to separate two situations. In the first, the measurement itself is inaccurate (the sensor-data family). In the second, an accurate measurement is placed in the map at a position or time that does not match where the robot really was (the odometry, transform and timing families). Even sound LiDAR measurements end up misplaced if a frame link does not match the robot or if the running components disagree about the time, and a wheel-based estimate accumulates error even when the scan is sound. **Example:** the scout's wall could look doubled after motion even when its scan is perfectly steady while the robot stands still; that pattern points towards placement during motion rather than towards the sensor.

The skill is to **isolate** which family a symptom belongs to, with small tests.

Driving and surroundings also affect mapping, even when all three inputs are working. Successive scans need to see some of the same features so the mapper can line them up. Fast turns or a featureless corridor can reduce that overlap. Revisiting a recognisable place can help the mapper correct accumulated drift; this is **loop closure**.

#### Choose a testable cause

Once a symptom has a name, turn it into a statement you can test. Record your reasoning as a short chain:

> **symptom → possible cause → test**

- **Describe before you explain.** For edges, first describe the shape (clean or ragged) before naming a cause.
- **Test possible drift.** For a doubled wall, compare the wheel-based motion estimate with the simulator's true motion. Unlike the known lab dimensions, which check the map, the simulator's true pose (`/ground_truth`) is an independent reference for the wheel estimate.
- **Check revisits.** Ask whether the route revisited visible features, so that the mapper had a chance to recognise a place and correct drift (loop closure).

**Worked example.** You notice a duplicated wall near the place where the scout returned to its starting area.

| Step | Your record |
|---|---|
| Symptom | one wall appears as two parallel traces near the return route |
| Possible cause | accumulated odometry drift that was not corrected when the scout came back |
| Test | run `odom_vs_truth` while driving straight and turning, and compare `/odom` with `/ground_truth`; also review whether the route revisited recognisable features |

The comparison with `/ground_truth` can support or weaken the drift hypothesis, but the duplicate alone does not establish a wheel error. A doubled wall can justify more than one test; the ordered workflow in section 5 tells you which to run first.

### 5. A systematic diagnosis workflow

Work through these steps in order. When a check shows something unexpected, stop there, correct it, and repeat that check before moving on.

The order is deliberate. **Start with the inputs** (steps 1 to 3): the scan data, the scan while the robot stands still, and the wheel motion estimate. **Then check placement** (steps 4 and 5): frame links say *where* each measurement belongs, and the clock says *when*. The drive plugin (`scout_diff_drive`) links `odom` to the robot base, and `robot_state_publisher` links the base to the LiDAR; a missing link or mismatched time affects where every scan is placed. Only **after** that, review the SLAM settings and the route (steps 6 and 7). Checking inputs and placement before changing settings saves you from adjusting a setting to compensate for something that lies elsewhere. **Example:** compare the scan's reported `range_max` (8.0 m for the scout) with `max_laser_range` in the SLAM parameters; an irregular-looking wall on its own is not a reason to change `resolution`. Similarly, warnings about old or dropped messages can point to a clock disagreement rather than to the map geometry.

| Step | Question | How to check | What would call for a closer look |
|---|---|---|---|
| 1 | Is scan data present, steady and in the right frame? | `ros2 topic hz /scan`; `ros2 topic echo /scan --once --no-arr` (frame_id, range limits); Module 3: `ros2 run amr_sim sensor_rates --ros-args -p use_sim_time:=true -p topic:=scan -p type:=scan -p expected_rate:=10.0 -p expected_frame:=lidar_link` | rate far from 10 Hz or irregular; frame not `lidar_link`; `range_max` (8.0 m) smaller than `max_laser_range` |
| 2 | Is the scan **stable** when the robot is stationary? | in RViz2 with Fixed Frame `odom`, watch the LaserScan while the robot stands still | the scan lines jitter strongly or the shape rotates |
| 3 | Is **odometry** consistent? | Module 3: `ros2 run amr_sim odom_vs_truth --ros-args -p use_sim_time:=true`, then drive straight and turn; it compares the distance and angle from `/odom` with the true values from `/ground_truth`; see also the decay-time test below | a large and growing odometry error |
| 4 | Is the **transform tree** correct? | With simulation time, use `ros2 run tf2_tools view_frames --ros-args -p use_sim_time:=true` and look for `odom → base_link → lidar_link`. Inspect the individual links with `ros2 run tf2_ros tf2_echo odom base_link` and `ros2 run tf2_ros tf2_echo base_link lidar_link` (documented scout translation about `[0.080, 0.000, 0.080]` m). Module 3: `ros2 run amr_sim frame_inspector --ros-args -p use_sim_time:=true` | a missing link after checking time; a child with two different parents; competing publishers of the same link, such as `map → odom`; a LiDAR mounting offset or rotation inconsistent with the robot description |
| 5 | Is **time** consistent? | all nodes agree on `use_sim_time`; `ros2 topic echo /clock --once` | warnings about messages from the past or dropped by the message filter |
| 6 | Are the **SLAM settings** reasonable? | review the parameter file (`scan_topic`, `base_frame`, `max_laser_range`, `resolution`, travel thresholds, `do_loop_closing`) | a frame or topic name that does not match the robot; settings far from the defaults |
| 7 | Was the **driving and environment** reasonable? | review the exploration: speed, coverage, loops; featureless corridors; moving objects | fast turns; no overlap; long empty corridors |

**Two advantages of the simulation.** The Module 3 world provides a known layout, and `/ground_truth` provides the simulator's reference pose. On real hardware, do not assume these simulator references are available; compare the map with an independent reference such as a measured floor plan. Use the known lab dimensions from the previous unit as a ruler: compare the inner wall faces with the 8 m × 6 m interior and the outer edges with about 8.2 m × 6.2 m including the walls. At 5 cm per cell, the interior is about 160 × 120 cells, the doorway about 18 cells and a pillar about 8 cells across. A size or shape discrepancy is a reason to investigate, not proof of a particular cause. `ros2 service call /reset_world std_srvs/srv/Empty` puts the world back to the start so that a test can be repeated (restart SLAM Toolbox afterwards).

#### The decay-time test: checking scan placement during motion

In RViz2 (started with `--ros-args -p use_sim_time:=true`) set the **Fixed Frame** to `odom` (not `map`) and set the LaserScan display's **Decay Time** to a few seconds so that recent scans stay visible. Then drive the robot slowly past a stationary wall.

- If recent scan lines **stay on top of each other**, their placement is consistent over the short distance you tested. You can also examine SLAM settings, driving and the surroundings, but overlap alone does not show that any of them is the cause.
- If the wall **smears or doubles** during slow motion even though the scan was steady at rest, check odometry, frame links and timing. The effect is visible before map correction, but this test does not tell you which of those inputs is responsible.

This is an **example technique**; it needs no extra software and is a good first test.

**Why Fixed Frame `odom`?** In the `odom` frame, RViz2 places each scan using only odometry and the frame links, before SLAM applies any map correction. Keeping recent scans visible with Decay Time lets you see whether the same wall stays in the same place as the scout moves. **Example (a documented expectation, not a measured result):** the scout moves slowly past a stationary lab wall; if short-distance placement is consistent, the retained scan marks of that wall lie on top of each other instead of fanning out.

#### What does smearing tell us?

Test your reasoning with this scenario. The scans are steady while the robot stands still, but smear during slow motion with Fixed Frame `odom`. Which conclusion follows?

- **A.** The LiDAR has stopped working.
- **B.** Check odometry, frame links and timing.
- **C.** The SLAM settings definitely need changing.

**Answer: B.** Steady scans at rest do not guarantee that scans are placed correctly during motion. Smearing in `odom` points to placement before SLAM correction, so it is a reason to check how scans are placed, but it does not identify whether odometry, frame links or timing is responsible. A is not supported, because the scan was steady at rest. C claims a certainty the test cannot give. Follow up with targeted checks: use `odom_vs_truth` to investigate the motion estimate, and the TF and clock checks (steps 4 and 5) to investigate placement. A symptom guides the next check; it is not a verdict.

### 6. Practical activity: inspect a map and choose a testable cause

**Purpose.** Practise reading a map carefully and linking symptoms to causes.

**Prerequisites.** A saved map: either your own (`~/maps/lab/lab_v1`) or one supplied by your instructor. This reading does not include a real example map, because none was produced by the author. For the optional odometry test, the Module 3 simulation must be running.

**Steps**

1. Run the check script from the earlier unit on the YAML (`python3 check_map.py ~/maps/lab/lab_v1.yaml`) and note the size in metres. Does it match the lab (about 8.2 m × 6.2 m including the walls)?
2. Open the image in a viewer. For each item in section 2, write "good", "doubtful" or "needs attention", with one visible reason.
3. For every item rated doubtful or needs attention, name the **symptom** from section 3 and propose a **likely cause family** (sensor, odometry, transform/timing, or driving/environment).
4. Choose the quickest test for each hypothesis from the workflow in section 5. Measure the room size, the doorway and a pillar in the map and compare them with the lab (previous unit).
5. If the simulation is running, perform the decay-time test (section 5) and run `odom_vs_truth` while driving a short loop; note how large the odometry error becomes.
6. Write a short conclusion: what you observed, what you believe caused it, and how you would remap to improve it (for example slower driving, a loop closed at the end, more coverage).

**Expected observations.** A written diagnosis with a symptom, a hypothesis and a planned test for each item you flagged (symptom → possible cause → test, as in section 4). A map in which every item is rated good is also a valid outcome; then record the checks that support that.

---

## Part B — Introducing AMCL-style localisation

### 7. Localisation when a map already exists

With a saved map, the robot no longer needs to build one. It needs to answer a different question: **"Where am I in this map?"** This is **localisation**. The robot estimates both its **position** on the saved map and its **heading**, the direction it faces. Together these make up its **pose**. **Supplementary example:** the scout can be beside the same doorway while facing the opening or facing along the wall. Its position is the same, but the view from its distance sensor is not.

Think of returning to the lab with the saved map in hand. The map stays exactly as it is; it is now a **reference**, not something the robot is trying to redraw. What the robot does not yet know is its own pose. Localisation is the task of working that out, and **AMCL** (introduced next) is the estimator this unit uses for it. AMCL estimates the pose without changing the map.

### 8. What AMCL does: how guesses become estimates

**AMCL** (Adaptive Monte Carlo Localisation) estimates the robot's pose `(x, y, θ)` in a **known** 2D map using a **particle filter**. In Nav2 it is provided by the package `nav2_amcl`. The idea, without mathematics:

1. **Particles.** The filter keeps many guesses ("particles") of where the robot might be. Each particle is a candidate pose.
2. **Predict.** When the robot moves, odometry says how far; every particle is moved by that amount plus a little random noise, since odometry is imperfect.
3. **Weigh.** For each particle, use the map to ask what the LiDAR would see from that position and heading. Give more weight to guesses whose expected view agrees better with the actual scan.
4. **Resample.** Use those weights to keep more copies of better-supported guesses and fewer of the others. Repeat the cycle as the robot moves and collects scans. The guesses can gather into a cluster, but use the checks in section 13 to judge whether that estimate fits the scout's actual surroundings and motion.
5. **Output.** The estimated pose is published, together with the transform `map → odom` (the correction between odometry and the map).

Predict, weigh and resample repeat in a cycle; this repeating cycle is what makes it a **particle filter**. Motion shifts the whole collection of guesses; the scan comparison then gives those guesses different amounts of support. Only the **weigh** step uses the current scan. Resampling acts on the weights that weighing produced; it does not compare the scan with the map again. The two outputs serve different roles: the pose is the estimate itself, and `map → odom` is the frame link that relates wheel-based odometry to the map.

**Example: a doorway observation (illustrative).** Suppose the scout's scan shows the dividing-wall doorway straight ahead, a short distance away. Picture three guesses:

| Guess | Where it puts the scout | What the map says it would see | Effect of weighing |
|---|---|---|---|
| A | beside the doorway, facing the opening | an opening straight ahead | agrees with the scan: more weight |
| B | same position as A, facing along the wall | a wall running alongside, no opening ahead | disagrees: less weight |
| C | on the far side of the lab, near an outer wall | a solid wall ahead | disagrees: less weight |

After resampling, there are more copies of guesses like A and fewer like B and C. The doorway observation supports guesses that put the doorway where the scout's scan sees it. Guesses A and B also show why heading matters: the same position with a different heading predicts a different view.

At the start the filter needs a rough idea of where the robot is. You give it an **initial pose** (for example with RViz2's *2D Pose Estimate* tool); with a good initial pose the particles quickly converge. A starting estimate gives the guesses a useful neighbourhood to begin in; motion then supplies successive observations that sharpen the estimate.

**AMCL localises; it does not map.** It never changes the map: it only reads the map and decides where the robot is. **Example:** if a wall in the saved map does not match the real lab, AMCL can change its estimate of the robot's pose but not that wall. Return to map diagnosis (Part A) and remap if the findings call for it.

### 9. Mapping with SLAM Toolbox versus localisation with AMCL

| | **SLAM Toolbox (mapping)** | **AMCL (localisation)** |
|---|---|---|
| Needs a map first? | no | **yes** (loaded by the map server) |
| Output | a **new/updated map** and `map → odom` | the robot **pose** and `map → odom` |
| Changes the map? | yes | **no** |
| Typical use | exploring a new place | using a known place |
| Publishes `/map`? | yes | no (the map server does) |

**Keep one source of `/map` and one publisher of `map → odom`.** Before starting localisation, stop SLAM Toolbox, any standalone `map_server` used for inspection, and any temporary `map → odom` test publisher (`static_transform_publisher`) still running from the earlier exercises. The localisation launch starts its own `map_server` to publish the saved map; AMCL supplies `map → odom`. The drive plugin and `robot_state_publisher` still provide the robot's usual frame links.

**Who provides each link.** It helps to compare the two modes side by side:

| Mode | `/map` comes from | `map → odom` comes from | `odom → base_link` | `base_link → lidar_link` |
|---|---|---|---|---|
| Mapping | SLAM Toolbox (builds and publishes it) | SLAM Toolbox | `scout_diff_drive` | `robot_state_publisher` |
| Localising | `map_server` (publishes the saved map) | AMCL | `scout_diff_drive` | `robot_state_publisher` |

Only the provider of `/map` and of the first link, `map → odom`, changes between the two modes; the scout's own frame links keep doing their usual jobs. **Example:** a leftover Module 3 temporary identity transform (`static_transform_publisher` from `map` to `odom`) can still compete with AMCL even after SLAM Toolbox has stopped, which is why it appears in the list of things to stop.

### 10. Roles of the map, scan, odometry and frames

| Ingredient | Role in localisation |
|---|---|
| **Map** (from `map_server`, topic `/map`) | the reference against which scans are compared |
| **LiDAR scan** (`/scan`) | what the robot currently sees |
| **Odometry** (`odom → base_link` transform) | the motion estimate used to move the particles |
| **`base_link → lidar_link` transform** | places the scan correctly relative to the scout |
| **`map → odom` transform** (published by AMCL) | links the odometry frame to the map frame |
| **Initial pose** (`/initialpose`) | the starting guess |

### 11. Preconditions: what must be ready

Each precondition below feeds a particular part of the cycle in section 8, so you can explain why it matters instead of memorising a checklist:

- the **map** (the reference) and the **scan** (the current view) together feed the **weigh** step;
- the **odometry** (wheel motion) feeds the **predict** step;
- the **frame links** and **shared simulated time** make sure the scan is **placed** correctly before it is compared with the map;
- the **initial pose** sets up the starting collection of guesses (particles);
- having **only one** `map → odom` publisher lets AMCL's correction be the one the rest of the system uses.

**Example.** If the scan is present but labelled with a frame that does not match the robot, the data is there but the precondition "suitable scan data with a correct frame" is still not met: the scan would not be placed where it belongs before weighing.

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

In the copied file, find `amcl` → `ros__parameters`. For the `scout`, set `base_frame_id` to `base_link` and `laser_max_range` to `8.0`. Set `set_initial_pose: false` for the manual practical; add the entry under `ros__parameters` if it is absent. This lets you inspect the display before giving a starting pose in RViz2. Confirm the other entries against your copy and the robot's documented names. The example below is not a list of defaults for every Nav2 installation:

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
| `laser_max_range` | the longest scan range AMCL uses; use the scout LiDAR's documented maximum of 8.0 m |
| `robot_model_type` | the motion model; the differential-drive model suits a differential-drive robot |
| `laser_model_type` | how scans are compared with the map |
| `min_particles`, `max_particles` | the range of particle counts |
| `tf_broadcast` | whether AMCL publishes `map → odom` |
| `set_initial_pose` | whether to start from a configured pose (`initial_pose` with `x`, `y`, `z`, `yaw`) instead of waiting for one set in RViz2 |

**Supplementary explanation.** Some nodes go through managed startup states, called their **lifecycle**. A node can appear in the node list before it is **active**, meaning ready to do its work. The **lifecycle manager** configures and activates the map server and AMCL in this launch. Section 13 shows how to check whether both are active.

**Launch (Terminal 2)**, with the simulation running in Terminal 1 and SLAM Toolbox stopped. Nav2 provides a launch file that starts the map server, AMCL and a lifecycle manager together:

```bash
ros2 launch nav2_bringup localization_launch.py --show-args
ros2 launch nav2_bringup localization_launch.py map:=$HOME/maps/lab/lab_v1.yaml params_file:=$HOME/nav2_config/localization_params.yaml use_sim_time:=true
```

Run the first command on its own. It lists the inputs the installed launch file accepts. Check for `map`, `params_file` and `use_sim_time` before using the second command. Pass `use_sim_time:=true` explicitly for the simulation. If the names differ, do not run the example unchanged or guess replacements. Check that you have loaded the intended Humble setup and are inspecting Nav2's `localization_launch.py`; if the interface still differs, leave the launch **not verified**. Before launching, confirm the shutdowns in section 9. This launch starts its own map server.

**Give the initial pose.** In **Terminal 3** start RViz2 (`ros2 run rviz2 rviz2 --ros-args -p use_sim_time:=true`; Fixed Frame `map`, Map display with Transient Local durability). Choose the **2D Pose Estimate** tool in the toolbar, click where the robot is on the map and drag in the direction it faces. If the map was built from the default spawn and the simulation was restarted with the default spawn, the robot is **at the map origin facing +x** (map position (0, 0), heading 0), because the map frame's origin is the pose the mapping run started from. (As optional alternatives, set `set_initial_pose: true` with `initial_pose: {x: 0.0, y: 0.0, z: 0.0, yaw: 0.0}` in the parameter file, or publish a `geometry_msgs/msg/PoseWithCovarianceStamped` on `/initialpose`.)

**Map coordinates versus Gazebo world coordinates (worked example).** The same physical point can have different coordinates in the Gazebo world and in the saved map, because the map's origin is the pose the mapping run started from, not the Gazebo world origin. For a map built from the documented default spawn (world x = −3.0 m, y = 0.5 m, facing +x), the spawn point itself is map (0, 0). To convert a world position to a map position, add (3.0, −0.5) m. For example, if the scout drives 2 m straight along +x from the spawn, the world position is (−1.0, 0.5) and the map position is (−1.0 + 3.0, 0.5 − 0.5) = (2.0, 0.0). This shortcut applies only when the mapping run and the current run both start at that same default position and heading; for any other start, give the scout's actual starting pose on the map.

**Supplementary display reminder (Unit 5).** ROS2 delivery settings are called **Quality of Service (QoS)**. For the RViz2 Map display, **Transient Local** durability lets RViz2 request a map that was already published, provided the map publisher offers that durability. If the map does not appear, first check that the map server is active and loaded the intended YAML; then check the Map display setting.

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
  python3 tools/make_nav2_params.py --only localization   skip navigation edits; still set existing use_sim_time entries to true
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

For the `scout`, the tool sets `amcl.base_frame_id` to `base_link`, `scan_topic` to `scan`, and `laser_max_range` to 8.0. It sets existing `use_sim_time` entries to `true` and prints what changed. Unlike the manual file in section 12, it also sets `set_initial_pose: true` and supplies the **map origin**, facing +x, as the initial pose. Use that automatic guess only if the map was made from the documented default spawn and the current run starts at the same position and heading. Otherwise supply the actual starting pose in the map. Use the manual configuration, not the automatically seeded one, for the before-and-after observation in section 15.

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

Instead of clicking *2D Pose Estimate* in RViz2, you can run this node to send a starting pose. If it finds a subscriber, it publishes the same pose three times in one run, then stops:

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

What it does: it waits (up to `wait_s` seconds) until something subscribes to `/initialpose`, then publishes a `PoseWithCovarianceStamped` in the `map` frame, with the same uncertainty RViz2 uses for its pose-estimate tool, three times. If no subscriber appears within `wait_s` seconds (for example because AMCL is not running yet), it logs the message `Nobody listens to /initialpose: is AMCL running?` instead of publishing.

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

> **Code status.** The Python files were syntax-checked, and their logic (argument parsing, file loading, calculations) was tested on a computer with the ROS2 libraries replaced by stand-ins. They were **not run with ROS2, Gazebo or Nav2**: expect to test them and, where needed, correct them on the first real run.

> **Code status.** The launch file was executed once against stand-in launch modules to check the Python itself (names and imports). It was **not launched with ROS2**; argument names of the files it includes (for example `slam_params_file`, `map`, `params_file`) must be confirmed with `ros2 launch <package> <file> --show-args`.

### 13. Verify the localisation (high level): more than activity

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
| **Optional ground-truth check** (simulation only) | Supplementary guidance: stop the scout before taking the two readings with `ros2 topic echo /amcl_pose --once` and `ros2 topic echo /ground_truth --once --no-arr`. For a map started at the documented default spawn facing +x, convert the simulator's world x and y to map x and y by adding (3.0, −0.5) m. Compare the positions in the same frame and record the difference. This is a positional check, not a heading check or a numerical pass/fail test. Do not use this shortcut for a map built from a different starting pose. |

Before AMCL has an initial pose, the scan is not aligned with the map: that is expected. An unaligned scan at this stage is simply the view before the starting estimate; it does not mean AMCL has stopped working.

After giving the starting pose, separate **startup checks** from **checks on the estimate**. Active nodes, a pose in `map` and a `map → odom` transform show that the localisation components are producing the expected outputs. They do not show that the pose is correct. Look for scan alignment with the walls and for an estimate that follows the scout during gentle motion without jumps. Record missing evidence as **not verified**; if the scan remains rotated, start with the heading and LiDAR frame checks in section 14.

**Supplementary explanation: what "active" means.** `active` is a lifecycle state: it means the managed node is operational and doing its work. It describes the component, not the quality of the answer it produces. **Example:** both `/map_server` and `/amcl` can report `active [3]` while the scan in RViz2 is still rotated against the walls. In that case, recheck the starting heading first and then the `base_link → lidar_link` link. For each check, record either *observed* or *not verified*, and then decide whether the recorded scan alignment and motion support the estimate.

### 14. Choose the first check: symptoms and likely causes

When a verification check does not show what you expect, start from that observation, use the matching row below to name a **likely cause**, and choose the **first check**. A likely cause is a hypothesis to test, not a result. The rows fall into three broad kinds of observation:

- **missing output**, for example no `map → odom`: first check whether `/amcl` is active (`ros2 lifecycle get /amcl`); if it is active, look next at the initial pose and the launch output, because inactivity is only one possible cause;
- **output that is present but misaligned**, for example a rotated scan: first repeat *2D Pose Estimate* with the scout's actual heading; if the scan is still offset, check `base_link → lidar_link` (for the scout, the LiDAR frame is `lidar_link`);
- **conflicting output**, for example a flickering robot: first check that the known competing `map → odom` publishers (SLAM Toolbox and the Module 3 temporary transform) are stopped, so that AMCL is the single publisher. The node list on its own does not prove which node publishes that transform.

**Example.** The scout flickers in RViz2 after localisation starts. The documented first direction is to check for a competing `map → odom` publisher, not to change the saved map. After stopping the competing publisher, repeat the verification checks in section 13.

The table below lists documented symptoms; they are not results from a run.

| What you observe | Likely cause | First check or action |
|---|---|---|
| particles spread over the whole map and do not converge | no initial pose, or an initial pose far from the robot's actual pose; scan data that is unsteady or in an unexpected frame; map does not match the environment | set the initial pose again; check scan frame and rate; check the map |
| the estimated pose **jumps** or drifts away | odometry that drifts; featureless area; a laser transform that does not match the mounting | check odometry and transforms (Part A workflow) |
| scan rotated or offset against the map | an initial heading that differs from the robot's actual heading; a LiDAR frame or mounting transform that does not match the robot | repeat *2D Pose Estimate* with the correct heading; if the scan is still offset, check `base_link → lidar_link` |
| `map` frame does not exist / no `map → odom` | AMCL not active, or no initial pose yet, or lifecycle not started | `ros2 lifecycle get /amcl`; give the initial pose; check the launch output |
| messages that the initial pose could not be transformed in time | frames or time mismatch | check `odom_frame_id`, `base_frame_id`, `use_sim_time` |
| nothing happens when moving | `scan_topic` or `base_frame_id` does not match the robot's names | match the configuration to the real names |
| conflicting transforms, a flickering robot | SLAM Toolbox, the Module 3 temporary identity transform, or another node also publishes `map → odom` | stop the competing publisher, so that only AMCL publishes `map → odom` |
| the scan is misaligned from the start although the robot has not moved | the robot did not respawn at the pose the map started from (or the initial pose was given elsewhere) | respawn at the default spawn, or give the correct pose; remember the map frame is the starting pose, not the Gazebo world frame |
| the map is not displayed | map server inactive, a map path that does not point to the intended YAML, QoS | check `/map_server` state and the YAML path (earlier unit) |

### 15. Step-by-step practical activity: localise in the saved map

**Purpose.** Run AMCL against the saved map and verify, at a high level, that the robot is localised. **This is not a navigation exercise**; do not send goals.

**Prerequisites.** Use Ubuntu 22.04 LTS, ROS2 Humble Desktop, Gazebo Classic 11, the built Module 3 `amr_sim` workspace, the Part B packages listed under *Prerequisites and assumptions*, and the saved lab YAML and PGM. Load the setup files listed there in each terminal you use.

**Steps**

1. **Terminal 1:** start the scout simulation if it is not already running. The command below starts it at the documented default spawn. Do not start a second simulation.

   ```bash
   ros2 launch amr_sim bringup.launch.py
   ```

2. **Terminal 5:** check the robot inputs from section 11:

   ```bash
   ros2 topic hz /scan
   ros2 run tf2_ros tf2_echo odom base_link
   ```

   Look for a steady scan rate near the documented 10 Hz and for an available `odom → base_link` transform. These are expectations to verify on the scout; the WSL2 substitute publisher's rates are not representative of Gazebo. **Supplementary terminal guidance:** stop each continuous command with Ctrl+C after you have a usable reading before entering the next command.
3. **Terminal 5:** check the nodes and map files:

   ```bash
   ros2 node list
   ls ~/maps/lab/
   cat ~/maps/lab/lab_v1.yaml
   ```

   Check that `/slam_toolbox` is not listed. Confirm separately that any standalone inspection server and temporary `map → odom` test publisher have been stopped as in section 9; the node list does not establish who publishes that transform. Check that the YAML and PGM are present and that the YAML's `image` entry refers to the intended image. If an input or shutdown is uncertain, resolve it before launching; until then, leave the run **not verified**.
4. **Terminal 2:** copy and edit `~/nav2_config/localization_params.yaml` as shown in section 12. Use the scout settings in the example and keep `set_initial_pose: false` so that you can inspect the view before giving AMCL a starting pose.
5. **Terminal 2:** inspect the installed launch arguments and launch localisation with that manual parameter file as shown in section 12.
6. **Terminal 3:** open RViz2 (Fixed Frame `map`); add the Map display (Transient Local), a LaserScan display and, if available, the particle-cloud display.
7. Before giving a starting pose, inspect the map and scan in RViz2. Note what you can see; without a starting pose, do not expect reliable scan alignment or a clear pose estimate. If you cannot inspect the view, leave the before-and-after comparison **not verified**. **Supplementary suggestion:** before you click anything, write two short predictions: how the scan alignment will look now, and how it will look after a good starting pose plus gentle motion. The documented expectation (not an observed result) is that before the starting pose there is no clear robot pose and the scan does not line up with the map walls; after a good starting pose and gentle motion, the scan lines up better with the walls and the position and heading estimate settles. Compare your predictions with what you record in step 9.
8. Use *2D Pose Estimate*: click the scout's position on the map and drag in the direction it faces. Use the map origin facing +x only if the map was made from the documented default spawn and the scout is now at that same position and heading. Otherwise give its actual pose on the map (section 12).
9. **Terminal 4:** drive gently for a few metres as in section 12, using the command there for the plain or guarded simulation. Compare the scan alignment with the view before the starting pose, and watch whether the estimate follows the scout without jumps. Inspect the particles if that display is available.
10. **Terminal 5:** run the checks in section 13. Use the scan and motion observations to judge the estimate rather than relying on node activity alone. If a check does not show the expected result, use section 14 to choose the first check. The stationary ground-truth check is optional.
11. **Optional simulation exercise.** Once you have verified a working run, give a deliberately offset initial pose (for example 2 m away from the scout's actual position) and observe what changes. Restore the correct pose and repeat the verification checks.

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
  useful map: stop standalone map_server, SLAM Toolbox and the temporary map → odom publisher
          │
          ▼
  localise: launch map_server + AMCL; verify scan alignment and pose during motion (this unit, part B)
```

Only the first step **builds** a map; the later steps **use** it.

## 17. Quick reference: where to look first

| Observation | First thing to check |
|---|---|
| map does not match the lab | speed, coverage and loop closure are quick clues from the mapping run; for diagnosis, use the order in section 5, starting with scan data |
| no pose estimate yet | initial pose, scan topic and frame, lifecycle state, duplicate `map → odom` |
| transform warnings or missing frames | `view_frames`, frame names in the parameter files, `use_sim_time` |

## 18. Good habits to keep

- Use SLAM Toolbox to create a map and AMCL to localise in an existing map.
- Run SLAM Toolbox or AMCL, one at a time, so that only one node publishes `map → odom`.
- Let the localisation launch file start the map server; do not start a separate one in addition.
- Always give the initial pose, with the heading the robot is actually facing.
- Keep the Gazebo world frame and the map frame distinct: the map's origin is the robot's starting pose, not the world origin.
- Set `base_frame_id` to the robot's base frame (`base_link` for the scout) instead of leaving the default (for example `base_footprint`).
- Check transforms and timing before changing SLAM Toolbox settings: an irregular map can come from a transform or timing difference rather than from the settings.

## 19. Recap

- A useful map has thin, closed walls, straight where the real walls are straight, consistent geometry and coverage of the areas you need. Check three technical cause families: sensor data, odometry, and transforms/timing. Driving and surroundings also affect how much successive scans overlap.
- Name what you see before naming a cause: a symptom tells you what to check, and a likely cause is a hypothesis to test (symptom → possible cause → test).
- Diagnose in order: scan data, stationary stability, odometry, transform tree, time, SLAM settings, driving. The decay-time test with Fixed Frame `odom` checks short-distance scan placement before map correction. Overlap supports consistency over that short test; smearing calls for checks of odometry, frame links and timing.
- **Localisation** estimates the pose in a **known** map; **AMCL** does this with a particle filter using the map, the scan, odometry and the transforms, and publishes the pose and `map → odom`.
- AMCL needs a valid saved map, a suitable scan, odometry and transforms, no competing `map → odom` publisher, and an initial pose.
- SLAM Toolbox **maps**; AMCL **localises**; the complete workflow is map, save, load, diagnose, localise.

## 20. Knowledge check

1. Name three characteristics of a useful map.
2. What are the three families of causes behind map symptoms?
3. In the decay-time test with Fixed Frame `odom`, what does overlap support, and what should you check if the scans are steady at rest but smear during slow motion?
4. What question does localisation answer, and what does it need that SLAM does not?
5. Describe the predict, weigh and resample steps of a particle filter in one sentence each.
6. Why must SLAM Toolbox be stopped before AMCL is started?
7. Does AMCL create or modify the map? Explain.
8. Which step of the particle filter uses the current scan to decide which guesses fit, and what does resampling do with the result?
9. Both `/map_server` and `/amcl` report `active [3]`. Is the localisation verified? What else would you look for?

**Answers.** (1) for example thin closed walls, straight corridors where the world is straight, coverage of the areas you need, clean boundaries; (2) sensor data, odometry, and transforms/timing. Driving and surroundings also affect scan overlap; (3) overlap in `odom` supports consistent short-distance scan placement, but does not establish the cause of a map symptom. Smearing after a steady stationary scan calls for checks of odometry, frame links and timing without identifying which of them is responsible; (4) "where am I on this map, and which way am I facing?"; localisation needs an existing map; (5) predict: move the guesses using odometry plus variation; weigh: compare each guess's expected view from the map with the actual scan; resample: use those weights to keep more copies of better-supported guesses; (6) SLAM Toolbox would compete with AMCL for `map → odom` and with the map server for `/map`; (7) no: AMCL reads the map and estimates the pose in it; (8) the weigh step compares what each guess would see on the map with the actual scan; resampling then uses those weights to keep more copies of better-supported guesses and fewer of the others, without comparing the scan again; (9) not yet: active nodes, a pose in `map` and a `map → odom` transform show that the components are producing outputs. Look also for the scan lining up with the map walls and for an estimate that follows the scout during gentle motion without jumps; record anything you could not observe as **not verified**.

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

