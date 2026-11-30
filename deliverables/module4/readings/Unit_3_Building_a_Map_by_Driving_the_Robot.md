# Building a Map by Driving the Robot

## Learning objectives

After working through this reading you will be able to:

- prepare the simulated robot and SLAM Toolbox for mapping;
- explain the role of **keyboard teleoperation** (driving the robot from the keyboard) in generating a map;
- verify the robot's **velocity command topic** and its **message type**;
- start SLAM Toolbox and the teleoperation interface together;
- plan and carry out a simple, safe exploration path that covers boundaries, corridors and open areas;
- explain how robot movement and LiDAR observations contribute to the map;
- monitor `/scan`, `/map`, `/tf` and odometry while mapping, and observe the map growing;
- choose a steady mapping pace with smooth starts, stops and turns, and a route that keeps adding new views until the whole lab is covered;
- start from what you observe (a map that stays the same, commands sent on a different topic from the robot's, no scan data, or a map that smears or jumps) and choose the matching check.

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

**Supplementary reminder from Module 1.** A package groups related code and files, such as the scout programs in `amr_sim`. A workspace is the folder where you keep and build your packages. Run the setup block above in each new terminal: sourcing loads settings into that terminal only. The workspace's `install/setup.bash` makes its built packages available in addition to the base ROS2 installation. After `colcon build` finishes in the Module 3 workspace, source its `install/setup.bash` before using `ros2 run` for `amr_sim`.

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, file names and thresholds are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

Speeds, distances and the exploration route below are **teaching examples**. Adapt them to your robot's size and your world.

---

## 1. Introduction: how maps grow

SLAM Toolbox builds a map from what the robot's distance sensor (LiDAR) **sees**. A **scan** is one set of distance readings. Driving gives the sensor new viewpoints, so it can observe parts of the lab that were hidden from the starting point. **Supplementary startup clarification:** before the mapper receives a usable scan, do not expect a mapped patch. Once the first usable scan has been processed, look for an initial patch around the stationary scout and verify what appears on your system. In this module the driver is **you**, using the keyboard; driving a robot remotely like this is called **teleoperation**. This unit shows how to drive in a way that gives SLAM Toolbox good data, how to check the map as it grows, and how to start from what you observe and choose the next check.

**Example: the view from the start.** Picture the scout at its spawn point in the west room of the Module 3 lab, with SLAM Toolbox already running. Once a usable scan has been processed, you can look for a patch of the west room around the robot, bounded by the walls and obstacles its LiDAR can see. The south-east corridor lies in the other room, beyond the dividing wall, so the starting view cannot reveal all of it. Waiting at the start does not change this: the scout keeps seeing the same patch from the same place. To map the corridor, the scout has to drive to a place from which its LiDAR can see into it.

### From scans to cells

The map that SLAM Toolbox builds is an **occupancy grid**: it divides the floor plan into small square cells, like squared paper laid over the lab, and records for each cell what the LiDAR has observed there.

| Cell state | Meaning | Value in the `/map` message | Shown in RViz2 as |
|---|---|---|---|
| free | the LiDAR has observed open floor here | `0` | light |
| occupied | the LiDAR has observed an obstacle, such as a wall, here | `100` | dark |
| unknown | the LiDAR has not observed this cell yet | `−1` | grey |

(Section 5A shows a small program that counts these values; any other value is counted separately as `other`.)

Each LiDAR beam travels outwards from the scout until it meets something. The cells the beam crosses on its way are observed as open floor, and the place where it stops at a wall is observed as an obstacle. The beams do not continue through the wall, so the space on the far side stays unknown. **Example:** from the west room, the scout can map its side of the dividing wall while the east room behind that wall remains grey. Those east-room cells receive their first observations only once the scout has a view through the doorway or drives into the east room.

## 2. Move, match, extend: how movement and scans build the map

Two terms help here. The robot's **pose** is its position and the direction it is facing. **Odometry** estimates how the pose changes from the wheel motion; because small errors in that estimate add up, it **drifts** over time (drift is error that builds up gradually).

Each time the robot has moved far enough, SLAM Toolbox processes a new scan: it matches the scan to the existing map to correct the pose estimate, then adds the scan to the map (see the first unit). You can think of this as a four-step cycle that repeats as you drive:

1. **Move or turn.** You drive the scout; odometry gives a first estimate of the new pose.
2. **Match the scan.** After enough movement, SLAM Toolbox lines up the new scan with the existing map. Consecutive views overlap, so the new scan contains features that are already on the map.
3. **Refine the pose.** The match improves the pose estimate that odometry provided.
4. **Extend the map.** The new scan is added to the map, so cells that were unknown can become free or occupied.

**Example: a pass along the divider.** Suppose the scout drives slowly beside the dividing wall. The segment of wall already on the map is still visible in the next scan, together with a little new wall further along. SLAM Toolbox uses the shared segment to place the new scan, then adds the new part. If the scout had moved much further between scans, there would be less shared wall to line up.

Several consequences follow:

- **Movement brings new views.** While the robot stays still, it keeps seeing the same patch, so the map stays the same. SLAM Toolbox also waits until the robot has moved a minimum distance or turned a minimum angle (the parameters `minimum_travel_distance` and `minimum_travel_heading`) before it processes another scan, so very small movements do not change the map.
- **Smooth movement helps.** Consecutive scans need to overlap enough to be matched. Slow, steady motion gives similar successive scans; fast or jerky motion changes the view more between scans, leaving less overlap to match.
- **Coverage defines the map.** Cells never observed stay unknown. A corridor appears on the map once the scout has driven where its LiDAR can see into it; until then it stays grey.
- **Revisiting helps.** Returning to a place you have already mapped lets SLAM Toolbox correct accumulated drift (loop closure). A recognised return improves the map you already have; it does not replace exploring the areas you have not yet seen.

## 3. What a movement command carries: the velocity command topic

The scout's driver needs instructions for how fast to move forward or turn, not a destination or a target heading. These are **velocity commands**. **Supplementary reminder from Module 1:** a sender (publisher) writes messages to a named channel (topic), and a receiver (subscriber) listens on that channel.

**In the Module 3 simulation**, the documented direct path is from `keyboard_drive` to the `scout_diff_drive` Gazebo plugin on `/cmd_vel`. The message type `geometry_msgs/msg/Twist` describes the format, not the channel: the scout uses `linear.x` for forward speed in m/s and `angular.z` for turning speed in rad/s. Other setups can use different topics or message types, so check yours before driving.

Picture the documented path as three boxes in a row: the sender `keyboard_drive` → the named channel `/cmd_vel` → the receiver `scout_diff_drive`, with every message on the channel in the `geometry_msgs/msg/Twist` format.

**Example: two basic instructions.** The scout needs two kinds of instruction: drive straight, and turn in place. Each is a speed, not a destination:

| You want the scout to… | Field that carries it | Example values |
|---|---|---|
| drive straight ahead | `linear.x` (m/s) | `linear.x = 0.20`, `angular.z = 0.0`: forward at 0.20 m/s |
| turn in place | `angular.z` (rad/s) | `linear.x = 0.0`, `angular.z = 0.50`: turning at 0.50 rad/s without moving forward |

A turn-in-place instruction travels from `keyboard_drive` over `/cmd_vel` to the `scout_diff_drive` Gazebo driver as a **turning speed**. It does not say "face north" or "turn 90°"; the scout turns at that speed while the commands keep arriving. As a worked number, a quarter turn is π/2 ≈ 1.57 rad, so at 0.50 rad/s it ideally takes about 1.57 ÷ 0.50 ≈ 3.1 s.

```bash
# Terminal 2
ros2 topic list -t | grep -i -E "Twist|cmd_vel"
ros2 topic info /cmd_vel -v
ros2 interface show geometry_msgs/msg/Twist
```

- The first line lists matching topic names and types. Look for the documented command topic and check its type.
- The second line lists the senders and receivers for `/cmd_vel`. A subscriber count of 0 means no one is listening. A count above 0 is a good sign but not the whole answer: check which receiver is listed before driving. If a subscriber is listed but you cannot confirm that it is the intended receiver, keep the scout stopped until you can.
- The third line shows the message fields: `linear` and `angular`, each with `x`, `y` and `z`. It does not show whether anyone is listening.

**Supplementary example — output format only.** In the ROS2 Humble reference with a substitute robot publisher on WSL2, `Type: geometry_msgs/msg/Twist` identifies the format and `Subscription count: 1` counts the listeners. `Endpoint type: SUBSCRIPTION` marks `Node name: scout_substitute` as a listener. This is not output from the course Gazebo simulation and does not verify the Gazebo endpoint or `amr_sim keyboard_drive`. Do not look for `scout_substitute` in Gazebo; verify the intended receiver on your own system.

In the same substitute-robot check, the first command printed `/cmd_vel [geometry_msgs/msg/Twist]`, and `ros2 interface show geometry_msgs/msg/Twist` printed `Vector3 linear` and `Vector3 angular`, each with `float64` fields `x`, `y` and `z`. The same limits apply: this confirms the command form and its output format, not the course simulation.

**If you started the safety layer** (`ros2 launch amr_sim whole_system.launch.py`), the setup is different: commanders publish to **`/cmd_vel_in`**, the `command_guard` node limits the speed (at most 0.5 m/s and 1.5 rad/s) and stops the robot when commands stop arriving for 0.5 s, and only the guard publishes `/cmd_vel`. In that case `ros2 topic info /cmd_vel_in -v` shows `command_guard` as the subscriber, and the teleoperation tool must be pointed at `cmd_vel_in` (below). Both routes end at the same driver; the guarded route simply places a command limiter between the keyboard and the driver, so the keyboard's first receiver is `command_guard` rather than `scout_diff_drive`.

Write down the real topic name and message type before you drive.

### Move and stop deliberately: the course's keyboard program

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

The terminal must be in the foreground to receive key presses, and the program repeats the current command about ten times a second while the robot is moving. Releasing a movement key is not a stop instruction. Press `x` or space to stop, including before switching to the monitoring terminal.

**Example: a first test move.** Click Terminal 5 so that it has focus, press `w` briefly, then press `x`. The expected result is a short forward move followed by a stop; confirm this on your system before you start the route. Make `x` the key your fingers find first.

**Optional alternative.** The standard package `teleop_twist_keyboard` can be used instead: `ros2 run teleop_twist_keyboard teleop_twist_keyboard` (add `--ros-args -r cmd_vel:=cmd_vel_in` when the guard runs). Its keys differ (`i`, `,`, `j`, `l`, `k` to stop, `q`/`z` to change speeds); check its on-screen help.

### Choosing a mapping pace

The `keyboard_drive` defaults (0.2 m/s, 0.5 rad/s) are already slow and are a good starting point for mapping. Press `f` to go slower if the map smears; hold off on `r` until the map looks stable. Slow, steady movement is always safer for mapping.

Here, a **parameter** is a named setting of a program: `linear_speed` and `angular_speed` set the starting speeds of `keyboard_drive`, as in the command above. Keep three sets of numbers apart:

| Numbers | What they are |
|---|---|
| 0.20 m/s and 0.50 rad/s | the starting (default) speeds |
| for example 0.15 m/s and 0.4 rad/s | a lower starting pace you can choose with the parameters |
| 0.5 m/s and 1.5 rad/s | the program's upper limits, not recommended mapping speeds |

The defaults are a starting point, not a guarantee that every turn will map cleanly; watch the map and adjust.

**Worked numbers: how far the scout moves between scans.** The LiDAR delivers about 10 scans per second, so the scout's movement between two consecutive scans is its speed divided by 10:

| Pace | Movement between two consecutive scans |
|---|---|
| 0.20 m/s forward (default) | 0.20 ÷ 10 = 0.02 m (2 cm) |
| 0.5 m/s forward (program limit) | 0.5 ÷ 10 = 0.05 m (5 cm) |
| 0.50 rad/s turning (default) | 0.50 ÷ 10 = 0.05 rad (about 2.9°) |
| 1.5 rad/s turning (program limit) | 1.5 ÷ 10 = 0.15 rad (about 8.6°) |

The slower the pace, the more alike two consecutive views are, which supports the matching described in section 2. One press of `f` lowers both speeds by 10 %; from the defaults, that is 0.20 → 0.18 m/s and 0.50 → 0.45 rad/s.

**Example: a smeared divider.** If the dividing wall starts to look blurred or doubled while you turn near it, press `f` and continue more slowly rather than speeding up to finish the route.

---

## 4. Plan lab coverage: trace a useful route

The Module 3 lab is an 8 m × 6 m room. Plan before you drive, and plan for **views** as well as for movement: a path the robot can drive is not automatically a path that lets its LiDAR see every wall, corner and corridor. Positions below are in the **Gazebo world** frame (the frame of the Gazebo window and of `/ground_truth`); the **map** that SLAM Toolbox builds has its origin at the robot's starting pose, so a world position `(x, y)` appears in the map at about `(x + 3.0, y − 0.5)` when the robot starts from the default spawn (−3.0, 0.5) facing +x.

**Supplementary frame reminder.** In the plan below, +x points right and +y points up. At the default spawn the two frames use the same axis directions, so the conversion shifts the origin without rotating the coordinates. The divider at world x = 0 is about 3.0 m in the +x direction from the map origin; the divider itself has not moved.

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

(The map positions are **computed** from the Module 3 layout and the spawn pose; they are expectations, not measurements.) The robot is about 0.4 m wide. On a centred approach, the 0.9 m doorway leaves roughly 0.25 m on each side ((0.9 − 0.4) ÷ 2 = 0.25 m), and the stated 0.95 m corridor is slightly wider (about (0.95 − 0.4) ÷ 2 ≈ 0.275 m on each side). These are layout estimates, not measured clearances. Approach both slowly and centred.

**Worked example: converting positions.** Use (x + 3.0, y − 0.5):

- `pillar_1` at world (−2.0, 0.0) → map (−2.0 + 3.0, 0.0 − 0.5) = (1.0, −0.5).
- The doorway crossing point at world (0, 1.45) → map (0 + 3.0, 1.45 − 0.5) = (3.0, 0.95).
- The start at world (−3.0, 0.5) → map (−3.0 + 3.0, 0.5 − 0.5) = (0, 0), which is the map origin, as expected.

Use the world positions to drive (they match the Gazebo window), and the computed map positions to interpret what you see in RViz2.

### Trace a useful route

A systematic route in five legs:

1. **West room first.** Starting at the spawn point, follow the north wall, the dividing wall, the south wall and the west wall. On open wall-following stretches, aim to stay at least 0.5 m from walls and obstacles. That distance is not a requirement in the doorway or corridor. Pass the barrel, crate and `pillar_1` on the open side. If an optional gap looks too tight, skip it and look for an open viewpoint instead.
2. **Doorway.** Approach the doorway at y ≈ 1.45 at right angles to the dividing wall, centred, at the slowest speed, and pass through.
3. **East room.** Follow the east room's walls and pass `pillar_2` on the room side. Drive into the south-east corridor from its open (west) end, go to the end, turn on the spot and come back out.
4. **Close the loop.** Return through the doorway and finish at the start, so that SLAM Toolbox can recognise a place it has already mapped.
5. **Check for gaps.** The LiDAR's range is 8 m, but the lab's diagonal is about 10 m (√(8² + 6²) = √100 = 10 m), so from a corner the far walls can lie beyond the LiDAR's reach and stay grey. Drive through the middle of each room as well, and look for unknown (grey) areas next to the free space.

**Example: one return, then new views.** Return to the start once, so that SLAM Toolbox has a chance to recognise it. If grey areas remain, drive to new viewpoints facing them rather than repeating the whole loop. Reaching a feature gives the LiDAR a new view; check on the map that the view was placed correctly (the scan lines lie on the walls) before moving on.

**Driving habits that give SLAM Toolbox useful data**

| Choose | Instead of | Why it helps |
|---|---|---|
| a slow, steady speed | high speed | at high speed, scans differ too much for reliable matching |
| gradual starts, stops and turns | abrupt starts, stops and turns | abrupt changes make the pose estimate jump, and maps can smear |
| new viewpoints on each pass | repeating the same path many times without new views | repeating a path adds no information and can add error |
| visiting every area, including the corridor | leaving areas unexplored | unvisited areas remain unknown |
| a moderate pace on long empty stretches | long empty stretches at speed | with few features to match, the robot seems to slide |
| short turns in place | spinning in place for long | long spins let the odometry heading drift |
| passing gaps slowly and centred, or skipping a gap that looks too tight | squeezing through gaps with only a few centimetres to spare | collisions disturb the odometry |

---

## 5. Start and monitor: put scans on the map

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

Opening RViz2 is only the first step: an RViz2 window without these displays configured does not yet show the map and scan view you need, even if the robot is visible in Gazebo. Once the displays are set up, the key **alignment check** is: do the scan lines lie on the mapped walls?

**Supplementary reminder from Module 2.** A coordinate frame gives readings a common zero and axis directions. A transform tells RViz2 how to express a reading from one frame in another. To draw the scan on the map, the documented setup uses `map → odom` from SLAM Toolbox, `odom → base_link` from `scout_diff_drive`, and `base_link → lidar_link` from `robot_state_publisher`.

**Example: a reading on the divider.** A LiDAR distance reading is measured in `lidar_link`. To draw it on the mapped divider, RViz2 follows the chain `map → odom → base_link → lidar_link` to express that reading in the `map` frame. A published map and a scan that lines up with it are therefore two different pieces of evidence: `/map` can be publishing while the scan sits off the walls, and in that case the frame links and the clock are the places to look.

If `/map` is publishing but the display is empty, first check the Fixed Frame, the Map display's topic and its delivery setting. Transient Local allows a later listener to receive a retained map when the sender offers that setting. If the scan is visible but does not line up with the mapped walls, review the frame links and check that the programs use the simulator's clock. Also check whether fast or abrupt driving has distorted the map. These checks help narrow down where to look next; they do not identify which program is publishing a duplicate transform.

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

Each line answers a different question. Choose one live check at a time: pick the line that matches what you want to know rather than running all five at once.

| What to monitor | What it tells you |
|---|---|
| `ros2 topic hz /scan` | the scan is arriving at a steady rate (about 10 Hz) |
| `ros2 topic hz /map` | how often map messages arrive, once enough messages have arrived to report a rate. This does not show whether new cells were observed. For coverage, compare the map before and after exploring; for example, a corridor still shown in grey is still unknown. |
| `tf2_echo map base_link` | the robot's pose in the map changes as the robot moves |
| `ros2 topic echo /odom --once` | odometry changes when the robot moves |
| `odom_vs_truth` | the Module 3 program that compares the distance and angle from `/odom` with the true values from `/ground_truth`: it shows **how much the odometry is drifting** while you map (simulation only; a real robot has no ground truth) |

A rate check tells you whether messages are arriving, not what they contain. **Example:** if the corridor is still grey in RViz2, a steady `/map` rate does not show that the corridor has been explored; the map view does. In the same way, the simulator's true pose is a reference for checking drift, not a sensor that a real robot would have.

**Supplementary example — substitute robot, not the course simulation.** In the same ROS2 Humble check with a substitute robot publisher on WSL2 (see section 3), `ros2 topic hz /map` printed a rate only once map updates had arrived (about every 5 s in that setup), and `ros2 run tf2_ros tf2_echo map base_link` first printed `Lookup would require extrapolation into the past` for several seconds. In that check this was a normal start-up message: wait, or restart the command. `ros2 topic echo /odom --once` returned one message. `odom_vs_truth` and `map_progress` were not run in that check, and none of this verifies the Gazebo simulation or `amr_sim`.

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

What `map_progress.py` does: it subscribes to `/map`, counts the free, occupied and unknown cells each time the map is published, converts the free cells to an **area in square metres** (cells × resolution²) and compares it with `expected_free_area`. The default, 47.4 m², approximates the 8 m × 6 m lab interior (48 m²) minus the footprints of the pillars, the barrel and the crate. It does not model all wall footprints or the way the grid represents boundaries. Use the percentage to follow approximate progress, not to decide that the map is finished; check the outline, features, gaps and scan alignment as described in section 6. On Ctrl+C it prints how the free area grew.

**Worked example: from cells to square metres.** At a resolution of 0.05 m (5 cm, the resolution used in the example in section 6), each cell covers 0.05 × 0.05 = 0.0025 m², so 400 free cells make 400 × 0.0025 = 1.0 m² of free area. The default `expected_free_area` can be checked the same way from the Module 3 layout: the interior is 8 × 6 = 48 m²; the two 0.4 m pillars cover 2 × 0.16 = 0.32 m², the barrel (radius 0.25 m) about π × 0.25² ≈ 0.20 m², and the 0.3 m crate 0.3 × 0.3 = 0.09 m². That leaves 48 − 0.32 − 0.20 − 0.09 ≈ 47.4 m². In the illustrative output further below, 3.1 m² of free area is 3.1 ÷ 47.4 ≈ 6.5 % of that figure.

**Supplementary note on the printed fields.** These helpers count `−1` as unknown, `0` as free and `100` as occupied. Anything else goes into `other`; the calculation includes those cells in known area, but not in free area. The printed `origin` is the grid's position within the frame named by `frame_id`. It describes where the grid begins, not the coordinate zero used to plan the route or the scout's current position.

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

> **Code status.** The optional `mapping.launch.py` example has stand-in checks only, not ROS2 or Gazebo launch verification. As written, it declares `gui`, `verbose` and `rviz`. It passes `gui` and `verbose` to `bringup.launch.py` and `rviz` to `slam.launch.py`. The `slam_params_file` argument shown in section 5 belongs to `slam_toolbox online_async_launch.py`; `map` and `params_file` are documented for the separate `nav2_bringup localization_launch.py` file. None of these three arguments is declared by the wrapper shown here. To check the arguments of an installed launch file, use the following command form with that file's package and filename:

```bash
ros2 launch <package> <file> --show-args
```

---

## 6. Step-by-step practical activity: map the lab (drive, check, continue)

**Purpose.** Create a 2D occupancy-grid map of the Module 3 lab by driving the `scout` with the keyboard.

**Prerequisites.** Use the Module 3 environment listed under *Prerequisites and assumptions*. Build `amr_sim` and run the setup block in each terminal, including the setup file from the built workspace. Check that the Unit 2 SLAM Toolbox setup works with `base_frame: base_link` in `~/slam_config/slam_params.yaml`.

**Steps**

1. **Terminal 1:** start the direct simulation using the `bringup.launch.py` command in section 5. Wait for the scout to appear at the spawn point.
2. **Terminal 2:** use the verbose topic check in section 3. Verify that `/cmd_vel` carries `geometry_msgs/msg/Twist` and that the listener is the intended scout drive receiver. Write down the topic, type and receiver name as displayed. Do not assume the listing will print the literal plugin name or that any listener is the right one.
3. **Terminal 3:** start SLAM Toolbox. **Terminal 4:** start RViz2 and configure the mapping displays as in section 5. Before driving, check that the scout is visible, the command type and receiver are confirmed, and the mapping view is configured. If any check is not yet confirmed, keep the scout stopped and review the corresponding setup section or the symptom checks in section 7. Mark anything you cannot check as not verified. An open RViz2 window without the configured map and scan displays does not yet count as a configured mapping view, even if the scout is visible.
4. **Prediction:** before moving, say what you expect to see in RViz2 when the robot drives forward 1 m. (Expected: the map around the robot grows in the direction of travel; the scan lines stay on the walls.)
5. **Terminal 5:** start `ros2 run amr_sim keyboard_drive`. Drive forward a short distance (`w`), then stop (`x`).
6. The first move is a short check, not a measured metre. Check three things separately: did the robot move, do the scan lines lie on the mapped walls, and did the map grow? Do not record the prediction from step 4 as an observation. If control or the mapping view is not usable, keep the scout stopped and investigate before continuing. A robot can move without extending the map, so judge the three checks independently and mark each one as observed or not yet verified.
7. Follow the exploration plan of section 4: west room, doorway, east room and corridor, back through the doorway to the start. Approach each passage slowly and centred; if that is not possible at the moment, stop before the passage and record how far you got rather than speeding up.
8. When you need to check scan delivery, map updates or drift, stop with `x` before switching to the monitoring terminal. Use the relevant check in section 5.
9. Stop the robot with `x` when the map looks complete or if you need to pause with a partial map. **Leave SLAM Toolbox and the simulation running** for the next unit, which saves from the live `/map` topic. If you have only a partial map, record it as partial.
10. Write down the last feature reached, how long the drive took, any unknown areas or distortions, and the drift from `odom_vs_truth` if available. Sort any gaps into three groups: places you did not explore, places you explored but where the map does not match the lab (for example a doubled or blurred wall), and places you could not assess. Use the success checks below to judge whether the map is complete.

**Example: recording a partial drive.** Suppose you finish a session before reaching the doorway. Record the last feature you actually reached (say, the north end of the dividing wall) and mark everything beyond the doorway, including the corridor, as *not explored*. If a wall you drove past looks doubled, mark it *explored, map to check*. If you had no RViz2 view at all, mark the comparison *unavailable*. Reaching a feature and mapping it correctly are separate facts, so record them separately.

**Expected observations (illustrative).** The map starts as a small patch around the robot and grows as the robot moves. Walls appear as thin dark lines, free space as light areas and unexplored space as grey. If everything works, the map should show a rectangle of about 8 m × 6 m with the dividing wall, the doorway, the corridor and the obstacles as small marks (the pillars about 0.4 m across, so about 8 cells at 5 cm resolution). When you return to the start, the outline closes without an obvious double wall. Small imperfections are normal; large unexplained gaps or duplicated walls are worth investigating with section 7. A map that is being published is not, on its own, evidence of useful coverage: check what the map shows.

**How to verify success**

- The robot moves in response to the keys.
- `/map` is published repeatedly and the map in RViz2 grows.
- The scan lines match the walls of the map.
- The outline of the explored area is closed, with no large unexplained gaps or duplicated walls.
- The size of the map matches the lab: about 8 m × 6 m.

> **No result is claimed here.** This reading describes what a successful run looks like; the author has not run the simulation or produced a map, and no screenshot is included.

---

## 7. Start with the symptom: choose the next check

Start from what you actually observe and let the symptom choose the first check, rather than restarting everything. Each row below reads: *if you see this, look here, then check or do that*. **Example:** a `/map` topic that is publishing while RViz2 shows an empty view points first to the display settings (Fixed Frame and Durability Policy), not to the keyboard topic.

| If you see (symptom) | Where to look (likely cause) | What to check or do |
|---|---|---|
| **the map does not change** and the robot does not move | the command topic: the tool publishes on a different topic from the robot's, or the robot does not subscribe to it | `ros2 topic info <cmd_topic>` must show a subscriber; remap the tool to the correct topic |
| the robot moves but **the map does not grow** | SLAM Toolbox is not receiving scans, or minimum travel thresholds are not reached | check `ros2 topic hz <scan_topic>`; check `scan_topic`; move farther or turn more |
| `ros2 topic hz /scan` prints nothing | no scan data | check the simulator and the LiDAR; see the previous unit |
| teleoperation tool does nothing when keys are pressed | the terminal is not focused | click the teleoperation terminal |
| the robot drives but **the map smears or spins** | a fast pace, abrupt turns, or a timing/transform setting | slow down; check `use_sim_time`; check the transform chain |
| the map shows **duplicated walls** | odometry drift not yet corrected, or a fast pace | slow down; revisit places; the quality unit covers diagnosis |
| the robot cannot reach a corner | collision with obstacles | back up with `s` in `keyboard_drive` and approach more gently; if using `teleop_twist_keyboard`, check its on-screen help for the reverse key |
| RViz2 shows no map | the display's Fixed Frame or QoS (delivery) setting | Fixed Frame `map`; Map display Durability Policy Transient Local |
| the map keeps jumping | two nodes publishing `map → odom`, or inconsistent time | stop duplicates (including the temporary identity `map → odom` of Module 3); check `use_sim_time` |
| the robot does not move although `keyboard_drive` runs | the safety layer is running and the program publishes `cmd_vel` while the guard listens to `cmd_vel_in` | start it with `--ros-args -r cmd_vel:=cmd_vel_in` |
| `keyboard_drive` stops at once with a message about the terminal | it was not started in a real terminal window | run it in a normal terminal |
| after `ros2 service call /reset_world std_srvs/srv/Empty` the map no longer matches the lab | the world and the robot were reset but SLAM Toolbox still holds the old map | restart SLAM Toolbox after resetting the world |
| the robot is stuck against an obstacle | a collision | back up with `s` and approach more gently |

### Worked example: choose the next check

*Situation:* the scout responds to the keys, but its map never grows. Which check comes first?

- A. Change the keyboard topic immediately.
- B. Check `/scan`, `scan_topic` and whether the scout moved or turned far enough.
- C. Repeat the same route at higher speed.

*Answer:* **B.** The scout's motion shows that driving commands are getting through, so the keyboard topic is already reaching the robot. Motion does not show that SLAM Toolbox is receiving scans. Check whether scans arrive on `/scan` (`ros2 topic hz /scan`), whether the `scan_topic` setting tells SLAM Toolbox to listen there, and whether the scout moved or turned far enough (`minimum_travel_distance`, `minimum_travel_heading`) for another scan to be processed. If all of these look plausible, check the transform chain next. Option C adds speed, which reduces the overlap between scans, and repeats views the map already has.

## 8. Good mapping habits

- Check the robot's actual command topic before publishing to `/cmd_vel` (and use `cmd_vel_in` when the safety layer runs).
- Check that the teleoperation tool's default speed is slow enough before you start mapping.
- Keep the SLAM Toolbox node running until the map has been saved.
- Map the boundary of each room as well as the middle.
- Look for unknown (grey) regions next to free space and drive to view them.
- Spend driving time on new areas rather than repeating the same loop many times.

## 9. Recap: what you can now build

- The map grows only where the robot goes and sees; slow, steady, complete coverage gives the best result.
- Verify the **command topic and message type** (`geometry_msgs/msg/Twist`) before teleoperating, and remap the tool when the topic is not `cmd_vel`.
- Plan the route: boundary, interior, corridors, return to the start.
- Monitor `/scan`, `/map`, TF and odometry while mapping.
- Keep SLAM Toolbox running after the map is complete, so that the next step can save it.

Taken together, these points form one workflow: (1) **verify the receiver**: the topic, the `Twist` type and the intended subscriber; (2) **explore steadily**, so that scans overlap and each pass adds new views; (3) **check coverage** with `/scan`, `/map`, TF, odometry and the remaining grey areas, and use what you see to decide whether to explore farther or check a symptom; (4) **stop the robot** with `x`, leaving SLAM Toolbox and the simulator running. Stop the scout, not the mapper: the next unit saves the map from the live `/map` topic.

## 10. Knowledge check

1. Why must you check the velocity command topic rather than assume `/cmd_vel`?
2. What does a subscriber count of 0 on the command topic tell you?
3. Why does slow, steady driving help SLAM Toolbox match scans?
4. Why should the route end at the starting point?
5. The robot moves but the map never grows. What do you check?
6. Why must SLAM Toolbox keep running until the map is saved?
7. With the `command_guard` safety layer running, to which topic should the keyboard program publish: `/cmd_vel`, `/cmd_vel_in` or `/scan`?
8. SLAM Toolbox is running and the scout waits at its start point in the west room. Will waiting reveal the whole south-east corridor? Why?
9. Which single check tells you whether map messages are being published, and what does that check not tell you?

**Answers.** (1) robots use different topic names and some use other message types; (2) nothing is listening on that topic, so commands sent there cannot move the robot; (3) with modest movement between scans, familiar features such as the divider can stay in view. Overlap helps the mapper match the new scan to the map and helps keep the walls sharp; (4) a recognised return gives SLAM Toolbox a chance to correct accumulated error; (5) first check the scan topic and its rate, the `scan_topic` setting and whether the scout travelled or turned far enough; if these are plausible, check the transform chain; (6) the saving tool reads the live `/map` topic that SLAM Toolbox publishes; (7) `/cmd_vel_in`: `command_guard` listens there, limits the commands and is the only sender on `/cmd_vel` in the guarded setup; (8) no: the corridor lies outside the starting view, and waiting does not give the LiDAR a new viewpoint, so the scout has to drive to where it can see the corridor; (9) `ros2 topic hz /map` shows that map messages are arriving; it does not show whether new cells were observed, so use the map view (for example, whether the corridor is still grey) to judge coverage.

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

