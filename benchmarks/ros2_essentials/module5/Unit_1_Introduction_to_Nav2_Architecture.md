# Introduction to Autonomous Navigation and Nav2 Architecture

## Learning objectives

After working through this reading you will be able to:

- explain what **autonomous navigation** means in mobile robotics, and how it differs from **teleoperation**;
- describe the roles of the **map**, the **robot pose**, **sensor data**, a **navigation goal** and **velocity commands**;
- say what **Navigation2 (Nav2)** provides;
- describe the high-level architecture of Nav2: the **planner server**, **controller server**, **costmaps**, **behaviour tree navigator** and the lifecycle-managed supporting nodes;
- explain how Nav2 uses ROS2 **nodes, topics, services, actions** and **TF2**;
- relate **mapping**, **localisation** and **navigation**;
- list the inputs and outputs of a basic navigation pipeline and describe the end-to-end workflow: map → localisation → goal → planning → control → robot motion;
- inspect a running robot system and identify its navigation-related nodes and topics.

## Prerequisites and assumptions

This unit is mostly conceptual. A running simulation is needed only for the inspection activity at the end.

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

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, goal positions and file names are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

This module **assumes a suitable map and a localisation set-up already exist** (from the SLAM module). It does not repeat how maps are built.

---

## 1. Introduction and motivation

In the previous module you built a map of the lab by driving the robot with the keyboard, saved it, loaded it and localised the robot in it with AMCL. Every move of the robot was decided by a person. That does not scale: a delivery robot cannot wait for a human to steer it to every room.

The goal of this module is the next step: you tell the robot **where** to go ("the east side of the doorway") and it works out **how** to get there, drives, and avoids obstacles on the way. In Module 3 you wrote a small program, `route_basic.py`, that followed a list of waypoints using only the odometry. It had no map, no planner and no idea where the walls were; it could only stop when the LiDAR showed an obstacle ahead. **Nav2** is the standard ROS2 framework that does the whole job properly.

## 2. What autonomous navigation means

**Autonomous navigation** is the ability of a mobile robot to move from its current position to a requested goal position **without a human steering it**, using a map or a model of its surroundings, an estimate of where it is, and its sensors to avoid obstacles.

| | **Teleoperation** | **Autonomous navigation** |
|---|---|---|
| Who decides the motion? | a person, continuously | the robot's software, after one goal |
| Input to the robot | velocity commands (`/cmd_vel`) from keys | a **goal pose** on the map |
| Needs a map? | no | yes (usually) |
| Needs to know its position? | no (the person sees it) | yes (localisation) |
| Avoids obstacles | the person | the robot (costmaps, planner, controller) |
| Typical use | exploring, mapping, testing | deliveries, patrols, inspection |

Autonomous navigation answers three questions again and again:

1. **Where am I?** (localisation)
2. **Where do I want to go, and which route is free?** (planning)
3. **What velocity do I command right now to follow that route without hitting anything?** (control)

## 3. The ingredients of navigation

| Ingredient | What it is | Where it comes from in this module |
|---|---|---|
| **Map** | the static picture of the environment (walls, doorways) | the saved map `lab_v1` published by the map server |
| **Robot pose** | the robot's position and heading **in the map frame** | AMCL, through the transform `map → odom` combined with `odom → base_link` |
| **Sensor data** | what the robot currently sees, to detect obstacles not on the map | the LiDAR scan on `/scan` |
| **Navigation goal** | the pose the robot should reach (position plus heading) in the map frame | you, through RViz2 or a command |
| **Velocity commands** | the speeds sent to the robot's motors | published by Nav2 on `/cmd_vel` (`geometry_msgs/msg/Twist`) |

## 4. What Nav2 provides

**Navigation2 (Nav2)** is the ROS2 navigation stack, a set of cooperating servers that together turn a goal into robot motion. It provides: path planning on a map, local obstacle avoidance and path following, costmaps that describe where the robot may and may not go, recovery behaviours for when the robot gets stuck, waypoint following, and tools to start, monitor and visualise all of this. Nav2 is configurable: planners, controllers and costmap layers are **plugins** that can be exchanged, and one **parameter file** describes the whole set-up.

---

## 5. The architecture of Nav2

```text
                         goal pose (RViz2 "Nav2 Goal" or an action client)
                                        │
                                        ▼
                        ┌──────────────────────────────┐
                        │   BT Navigator               │  action: navigate_to_pose
                        │   (runs a behaviour tree)    │
                        └──────┬──────────┬────────┬───┘
                 ComputePath   │          │        │   recoveries
                 ToPose        ▼          ▼        ▼
                        ┌──────────┐ ┌───────────┐ ┌────────────────┐
                        │ Planner  │ │Controller │ │ Behavior server│
                        │ server   │ │ server    │ │ (spin, backup, │
                        └────┬─────┘ └─────┬─────┘ │  wait)         │
                  uses       │             │ uses  └────────────────┘
                             ▼             ▼
                      global costmap   local costmap
                         (map frame)    (odom frame)          path ──► controller ──► cmd_vel ──► robot
                             ▲             ▲
        map server ──► map   │             │ LiDAR (/scan)
        AMCL ──► map → odom ─┴─────────────┘
```

The same pieces, with their roles:

| Component | Typical node name | Role |
|---|---|---|
| **BT Navigator** | `bt_navigator` | Receives the navigation goal (action `navigate_to_pose`) and runs a **behaviour tree** that calls the other servers in the right order and decides what to do when something fails |
| **Planner server** | `planner_server` | Computes a **global path** from the robot to the goal on the **global costmap** (action `compute_path_to_pose`); the planning algorithm is a plugin |
| **Controller server** | `controller_server` | Follows the path: at a high rate it turns the path, the robot's state and the **local costmap** into **velocity commands** (action `follow_path`); the local controller is a plugin |
| **Costmaps** | `global_costmap`, `local_costmap` | Grids that say how costly or forbidden each place is, built from the map and the sensors (next unit) |
| **Behavior server** | `behavior_server` | Recovery behaviours such as spin, back up and wait |
| **Smoother, velocity smoother** | `smoother_server`, `velocity_smoother` | Optional smoothing of paths and of velocity commands |
| **Waypoint follower** | `waypoint_follower` | Sends a list of goals one after another (action `follow_waypoints`; Unit 6) |
| **Lifecycle manager** | `lifecycle_manager_navigation` | Starts the navigation nodes in order and keeps them active |
| **Map server and AMCL** | `map_server`, `amcl` | The localisation side: the map and the robot pose (Module 4) |

(Node names are those of the default Nav2 bringup in Humble; you will check them on your system in the activity.)

### Behaviour trees, briefly

The BT Navigator does not hard-code the steps of navigation; it runs a **behaviour tree**, an XML description of a sequence of actions and conditions. A typical default tree reads, in plain words: *"compute a path, follow it, and re-compute the path about once a second; if something fails, clear the costmaps, spin, wait or back up, then try again; give up after too many failures."* You do not need to edit behaviour trees in this module; knowing that they decide the order and the recoveries is enough.

### Lifecycle-managed nodes

Most Nav2 servers are **lifecycle nodes** (you met the idea with the map server in Module 4): they have states such as *unconfigured*, *inactive* and *active*, and only do their job when **active**. A **lifecycle manager** node configures and activates them in the correct order at start-up (the Nav2 bringup does this when `autostart` is true). When navigation "does nothing", an inactive lifecycle node is a frequent reason.

## 6. How Nav2 uses ROS2 communication

| ROS2 mechanism | Used by Nav2 for | Examples |
|---|---|---|
| **Topics** | streams of data | `/scan` (input), `/odom` (input), `/map` (static map), `/plan` (planned path), `/cmd_vel` (output), costmap topics |
| **Services** | one-off requests | clearing costmaps, lifecycle transitions, loading a map |
| **Actions** | long-running tasks with feedback and a result | `navigate_to_pose`, `compute_path_to_pose`, `follow_path`, `follow_waypoints`, `spin`, `backup` |
| **TF2** | knowing where every frame is | `map → odom` (AMCL), `odom → base_link` (the robot), `base_link → lidar_link` (robot description) |
| **Parameters** | all configuration | one YAML file read at start-up |

Actions are central: a navigation request is an **action goal**, so you get **feedback** while the robot moves and a **result** at the end, and the goal can be **cancelled** (see the earlier reading on actions).

**TF2 is essential.** Nav2 needs the chain `map → odom → base_link → lidar_link`. If any link is missing or stale, planning or control fails. The robot provides `odom → base_link` and the LiDAR transform; **AMCL provides `map → odom`**.

## 7. Mapping, localisation and navigation

```text
   Module 4                                   Module 5
 ┌────────────────┐   saved map    ┌─────────────────────────┐  pose   ┌──────────────────────────┐
 │ SLAM (mapping) │ ─────────────► │ Localisation (AMCL)     │ ──────► │ Navigation (Nav2)        │
 │ builds the map │                │ "where am I in the map?"│         │ "go there, avoiding      │
 └────────────────┘                └─────────────────────────┘         │  obstacles"              │
                                                                       └──────────────────────────┘
```

- **Mapping** builds the map (done in the SLAM module).
- **Localisation** tells the robot where it is **in that map**.
- **Navigation** uses the map and the pose to move to goals.

Navigation therefore **depends on** localisation. If the robot's pose in the map is wrong, the global path is planned from the wrong place and the robot drives toward walls that are not where it thinks. In this module SLAM Toolbox is **not** running; the saved map and AMCL are.

## 8. Inputs and outputs of a basic navigation pipeline

| | Name | Type | Source or destination |
|---|---|---|---|
| input | `/map` | `nav_msgs/msg/OccupancyGrid` | map server |
| input | `/scan` | `sensor_msgs/msg/LaserScan` | LiDAR |
| input | `/odom` | `nav_msgs/msg/Odometry` | robot |
| input | TF: `map → odom → base_link → lidar_link` | `tf2_msgs/msg/TFMessage` | AMCL, robot |
| input | the goal | action `navigate_to_pose` (`nav2_msgs/action/NavigateToPose`), or a `geometry_msgs/msg/PoseStamped` on `/goal_pose` | you, RViz2 |
| output | `/cmd_vel` | `geometry_msgs/msg/Twist` | to the robot |
| output | `/plan` (and costmap topics) | `nav_msgs/msg/Path`, `nav_msgs/msg/OccupancyGrid` | for monitoring and RViz2 |
| output | action feedback and result | `NavigateToPose` | to the goal sender |

## 9. The end-to-end workflow

```text
 1. A saved MAP is loaded (map server).
 2. LOCALISATION (AMCL) estimates the robot pose in the map and publishes map → odom.
 3. You send a GOAL pose in the map frame.
 4. The PLANNER server computes a global path on the global costmap.
 5. The CONTROLLER server follows the path, producing velocity commands from the local costmap
    (which includes new obstacles seen by the LiDAR).
 6. The ROBOT receives /cmd_vel and moves; odometry and the LiDAR update the pose estimate.
 7. The behaviour tree monitors progress; recoveries run if the robot is stuck.
 8. The GOAL ends with a result: succeeded, failed or cancelled.
```

---

## 10. Step-by-step practical activity: inspect a running robot system

**Purpose.** To find, in a running system, the parts that navigation needs and to identify which Nav2 parts are present. This prepares the set-up in the next unit.

**Prerequisites.** The Module 3 environment from the prerequisites section; Nav2 installed. Nav2 itself does **not** need to be running for Part A.

### Part A: what does the robot system already provide? (about 15 minutes)

**Terminal 1** — the simulation:

```bash
ros2 launch amr_sim bringup.launch.py
```

**Terminal 4** — inspection (sourced as above):

```bash
ros2 node list
ros2 topic list -t
ros2 action list -t
ros2 topic info /cmd_vel -v
ros2 topic info /scan
ros2 topic info /odom
ros2 run tf2_ros tf2_echo odom base_link
ros2 run tf2_tools view_frames
```

What each command does:

- `ros2 node list`, `ros2 topic list -t`, `ros2 action list -t` list the nodes, topics (with message types) and actions that exist.
- `ros2 topic info -v` shows the type, publishers and subscribers of a topic. For `/cmd_vel` you want to know **who subscribes** (the robot's drive plugin) and who publishes (nobody yet).
- `tf2_echo` prints one transform; `view_frames` writes a PDF of the whole transform tree to the current directory (the file name contains `frames`).

Fill in this **readiness table** from what you find:

| Navigation ingredient | Present? | Evidence |
|---|---|---|
| a map topic `/map` | | `ros2 topic list` |
| LiDAR scan | | `/scan`, `LaserScan` |
| odometry | | `/odom`, `odom → base_link` |
| `map → odom` (a pose in the map) | | `view_frames` |
| a velocity command interface | | a subscriber on `/cmd_vel` |
| any Nav2 node or action | | `node list`, `action list` |

**Expected observations** (from the Module 3 and Module 4 materials; not run by the author): the scan, the odometry and the `/cmd_vel` subscriber are present; there is **no** `/map` topic, **no** `map → odom` transform and **no** Nav2 node or navigation action yet. Those are the things the next units add.

### Part B: identify the Nav2 parts on a running navigation system (instructor demonstration, or after Unit 2)

With Nav2 running (Unit 2 shows how), run in **Terminal 4**:

```bash
ros2 node list
ros2 lifecycle nodes
ros2 action list -t
ros2 node info /bt_navigator
ros2 topic info /cmd_vel -v
ros2 topic list | grep -i -E "plan|costmap|goal"
```

Fill in this **identification table**:

| Part | Look for | Found? |
|---|---|---|
| BT navigator | node `/bt_navigator`; action server `/navigate_to_pose` | |
| planner server | node `/planner_server`; action `/compute_path_to_pose` | |
| controller server | node `/controller_server`; action `/follow_path` | |
| costmaps | topics `/global_costmap/costmap`, `/local_costmap/costmap` | |
| waypoint follower | node `/waypoint_follower`; action `/follow_waypoints` | |
| lifecycle managers | nodes `/lifecycle_manager_localization`, `/lifecycle_manager_navigation` | |
| map server and AMCL | nodes `/map_server`, `/amcl` | |
| who drives the robot | publishers of `/cmd_vel` | |

`ros2 node info /bt_navigator` also lists its **action servers** (the goal interfaces) and **action clients** (the planner, controller and recovery actions it calls), which shows the architecture diagram above in a real system.

**How to verify success.** You can name the node and the topic or action that implements each box of the architecture diagram, and you can say which one publishes `/cmd_vel`.

> **No result is claimed here.** The expected observations describe what the Module 3 and Nav2 documentation lead you to expect; the author has not run them.

---

## 11. Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `ros2 node list` shows no robot nodes | the simulation is not running or not sourced | start `bringup.launch.py`; source the terminals |
| no `/scan` or `/odom` | the robot was not spawned or its plugins are missing | the Gazebo window; the Module 3 robot steps |
| `/cmd_vel` has no subscriber | the drive plugin is missing, or the topic name differs | `ros2 topic info /cmd_vel -v`; adapt the name |
| no Nav2 nodes in Part B | Nav2 is not started yet | Unit 2 |
| node names differ from the table | a different namespace or launch set-up | use `ros2 node list` and adapt |

## 12. Common mistakes

- Treating Nav2 as a single program: it is a set of cooperating servers.
- Confusing the **global** path (planner server) with the **local** velocity commands (controller server).
- Forgetting that navigation needs localisation: no pose in the map, no navigation.
- Assuming the topic and frame names without checking them.
- Expecting navigation to work while SLAM Toolbox or a temporary `map → odom` transform is still publishing.

## 13. Recap

- **Autonomous navigation** moves a robot to a goal on its own; **teleoperation** needs a person at every moment.
- Navigation needs a map, the robot's pose in it, sensor data, a goal and a way to send velocity commands.
- **Nav2** is a set of lifecycle-managed servers: the BT navigator, planner server, controller server, costmaps, behaviour server, waypoint follower and supporting nodes, coordinated by a lifecycle manager and configured by one parameter file.
- Nav2 communicates through topics, services, **actions** and TF2; the chain `map → odom → base_link → lidar_link` is essential.
- Mapping builds the map, localisation finds the pose in it, and navigation uses both: map → localisation → goal → planning → control → robot motion.

## 14. Knowledge check

1. What is the difference between teleoperation and autonomous navigation?
2. Which five ingredients does autonomous navigation need?
3. What does the planner server do, and what does the controller server do?
4. Which transform does AMCL provide, and why does navigation depend on it?
5. Why are lifecycle managers needed, and what does *active* mean for a lifecycle node?
6. Which action is the main interface for sending a navigation goal?

**Answers.** (1) with teleoperation a person decides the motion continuously, with autonomous navigation the robot decides after one goal; (2) a map, the robot pose, sensor data, a goal and velocity commands; (3) the planner server computes the global path on the global costmap, the controller server turns the path and the local costmap into velocity commands; (4) `map → odom`; the goal and the path are expressed in the map, so the robot's pose in the map must be known; (5) to configure and activate the nodes in the right order; *active* means the node is running and doing its job; (6) `navigate_to_pose` (`nav2_msgs/action/NavigateToPose`).

---

## References

- ROS2 Humble documentation: https://docs.ros.org/en/humble/
- Nav2 documentation: https://docs.nav2.org/
- Nav2 getting started: https://docs.nav2.org/getting_started/index.html
- Nav2 configuration guide: https://docs.nav2.org/configuration/index.html
- Nav2 concepts: https://docs.nav2.org/concepts/index.html
- Nav2 repository: https://github.com/ros-navigation/navigation2
- REP 105 (coordinate frames for mobile platforms): https://www.ros.org/reps/rep-0105.html
- Nav2 behaviour trees: https://docs.nav2.org/behavior_trees/index.html

> The links above were not re-checked by the author while preparing this material. Confirm them before publishing.

