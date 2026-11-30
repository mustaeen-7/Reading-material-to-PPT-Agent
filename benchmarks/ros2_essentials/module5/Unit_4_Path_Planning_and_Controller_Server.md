# Path Planning and Controller Server

## Learning objectives

After working through this reading you will be able to:

- explain what a navigation **path** is;
- distinguish **global path planning** from **local motion control**;
- describe the roles of the **planner server** and the **controller server**, and how a goal becomes a planned path;
- explain how the controller turns the path and the robot's state into **velocity commands**;
- explain the role of the costmaps in planning and control, and the relationship between path feasibility, obstacle avoidance and robot movement;
- describe the `NavigateToPose` action at an introductory level;
- observe navigation-related topics and actions with ROS2 CLI tools and visualise the planned path and the robot's motion in RViz2;
- recognise common failures: no valid path, blocked routes, controller failure, wrong motion limits and missing transforms;
- send a goal and observe the path and the resulting robot movement.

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

- Nav2 is running and ready (Unit 2), the robot is localised, and the costmaps look sensible (Unit 3).
- This unit **uses the planner and controller of the installed Nav2**. The default parameter file for Humble typically configures the `NavfnPlanner` as the planner and the DWB local planner as the controller; the identifiers and values quoted below are those typical defaults. **Check them in your parameter file** (section 7). This reading does not tune or compare planners and controllers.
- Terminal plan: **Terminal 1** simulation, **Terminal 2** Nav2, **Terminal 3** RViz2, **Terminal 4** commands and observation.

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, goal positions and file names are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

---

## 1. Introduction and motivation

Telling a robot "go to the east side of the doorway" involves two very different questions. The first is a **big-picture** one: of all the ways through this building, which one is free and short? The second is a **moment-to-moment** one: given where the robot is and what it sees right now, how fast should each wheel turn in the next fraction of a second? Nav2 answers them with two different servers, which is why navigation can be understood, and debugged, in two halves.

## 2. What a path is

A **path** is an ordered list of poses (position and heading) in the map frame from the robot's current pose to the goal. In ROS2 it is a `nav_msgs/msg/Path`: a header (with the frame, normally `map`) and an array of `geometry_msgs/msg/PoseStamped`. A path says **where** to go; it contains no speeds. Turning it into motion is a separate job.

## 3. Global planning versus local control

| | **Global path planning** | **Local motion control** |
|---|---|---|
| Server | planner server | controller server |
| Question | "Which route reaches the goal?" | "What velocity now, to follow the route and avoid obstacles?" |
| Looks at | the whole map | a small window around the robot |
| Uses | the **global costmap** | the **local costmap** |
| Runs | once per goal, and again when the route is re-planned (about once a second in the default behaviour tree) | at a high, fixed rate (typically 20 Hz) |
| Output | a `nav_msgs/msg/Path` (`/plan`) | a `geometry_msgs/msg/Twist` (velocity command) |
| Fails when | no route exists | the robot cannot follow the route (blocked, no progress) |

A helpful picture: the planner draws the **route on a road map**; the controller is the **driver** who steers to follow it and reacts to what appears on the road.

## 4. How a goal leads to motion

```text
 goal pose ──► BT navigator ──► planner server ──► path ──► controller server ──► cmd_vel_nav
 (map frame)   (behaviour       (global costmap)           (local costmap)            │
               tree)                                                                 ▼
                                                                          velocity smoother ──► /cmd_vel ──► robot
```

1. The goal arrives at the **BT navigator**, which starts its behaviour tree.
2. The tree calls the **planner server** (action `compute_path_to_pose`). The planner searches the global costmap and returns a path, which is published on `/plan`.
3. The tree calls the **controller server** (action `follow_path`) with that path.
4. The controller runs its loop: where is the robot now (TF), where on the path should it be going, which velocity keeps it on the path without touching anything in the local costmap? It publishes the command (in the default Humble bringup on `cmd_vel_nav`; the velocity smoother republishes it on `/cmd_vel`).
5. The **goal checker** decides whether the robot has reached the goal within the tolerance, and the **progress checker** whether it is making progress.
6. If planning fails or the robot gets stuck, the tree runs **recovery behaviours** (clear the costmaps, spin, wait, back up) and may re-plan; after too many failures the goal is aborted.

## 5. The planner server

The planner server computes the global path with a **planner plugin**. In the typical default configuration the plugin is called `GridBased` and is the `NavfnPlanner` (`nav2_navfn_planner/NavfnPlanner`), which searches the grid of the global costmap for the lowest-cost route (the details are beyond this module). What matters here:

- It plans on the **global costmap**, so the route keeps clear of walls by at least the robot radius and prefers low-cost cells (away from walls) where it can.
- **A goal that lies in a forbidden cell** (inside a wall, or too close to one) cannot be reached exactly. The parameter `tolerance` lets the planner end up to that distance (default 0.5 m) from the requested goal.
- With `allow_unknown: true` the planner may route through unknown space.
- A path exists only if there is a connected set of non-forbidden cells from the start to the goal. **If no such route exists, planning fails.**

The planner is also available as an **action** you can call directly, which plans without moving the robot: `compute_path_to_pose` (section 9).

## 6. The controller server

The controller server follows the path with a **controller plugin** (the local planner). In the typical default configuration it is `FollowPath` implemented by DWB (`dwb_core::DWBLocalPlanner`). At each cycle (the `controller_frequency`, typically 20 Hz) it:

1. reads the robot's pose and velocity,
2. takes the part of the path ahead of the robot,
3. **tries many candidate velocity commands** that the robot can reach within its limits,
4. **scores** each by how well it follows the path, approaches the goal and keeps away from obstacles in the **local costmap**,
5. sends the best one.

So the controller is where **obstacle avoidance** happens in real time: when a box appears on the path, the local costmap shows it, candidate commands that hit it score badly, and the robot steers around it or slows down. If the box makes the path impossible, progress stops and the behaviour tree takes over.

Other plugins in the controller server:

| Checker | Purpose | Typical default |
|---|---|---|
| **goal checker** (`general_goal_checker`) | decides that the goal is reached | `xy_goal_tolerance` 0.25 m, `yaw_goal_tolerance` 0.25 rad |
| **progress checker** (`progress_checker`) | decides that the robot is stuck | it must move at least 0.5 m within 10 s (`required_movement_radius`, `movement_time_allowance`) |

### Robot motion limits

The controller must not command more than the robot can do. The limits are in the controller's parameters (for DWB, entries such as `max_vel_x` and `max_vel_theta`, plus acceleration limits). Typical defaults are those of a small TurtleBot-like robot: about 0.26 m/s forward and 1.0 rad/s turning. For the Module 3 robot these are **within** what the robot allows (its drive plugin accepts speeds up to its torque and acceleration limits, and the Module 3 safety guard capped commands at 0.5 m/s and 1.5 rad/s), so the defaults are a safe start. If limits are set **above** what the robot can actually do, the robot lags behind the commands and the controller keeps failing to make progress.

An excerpt of the typical default configuration (illustrative; confirm in your file):

```yaml
planner_server:
  ros__parameters:
    planner_plugins: ["GridBased"]
    GridBased:
      plugin: "nav2_navfn_planner/NavfnPlanner"
      tolerance: 0.5
      use_astar: false
      allow_unknown: true

controller_server:
  ros__parameters:
    controller_frequency: 20.0
    progress_checker_plugin: "progress_checker"
    goal_checker_plugins: ["general_goal_checker"]
    controller_plugins: ["FollowPath"]
    progress_checker:
      plugin: "nav2_controller::SimpleProgressChecker"
      required_movement_radius: 0.5
      movement_time_allowance: 10.0
    general_goal_checker:
      plugin: "nav2_controller::SimpleGoalChecker"
      xy_goal_tolerance: 0.25
      yaw_goal_tolerance: 0.25
    FollowPath:
      plugin: "dwb_core::DWBLocalPlanner"
      max_vel_x: 0.26
      max_vel_theta: 1.0
```

## 7. The role of the costmaps

| | Planning | Control |
|---|---|---|
| Costmap | **global** (`map` frame, whole map) | **local** (`odom` frame, rolling window) |
| What it contributes | which routes exist, and which are safer | what is in the way **now** |

Path feasibility, obstacle avoidance and robot movement are connected through them:

- A path is **feasible** only if it stays out of forbidden cells of the global costmap.
- The robot **avoids obstacles** that the global costmap did not know about (a new box) through the local costmap.
- The robot **moves** only if the controller can find velocity commands that follow the path without entering forbidden cells and without exceeding the limits.

Because of the inflation, a path never runs closer to a wall than the robot radius. A gap narrower than `2 × robot_radius` does not appear in any path. In the lab, with `robot_radius` 0.25 m: the doorway (0.90 m) and the corridor (0.95 m) are usable, and the 0.55 m gap beside `pillar_2` is almost closed (Unit 3).

## 8. The `NavigateToPose` action (introduction)

The goal interface of Nav2 is the action `navigate_to_pose` of type `nav2_msgs/action/NavigateToPose`. As with every ROS2 action it has a **goal**, **feedback** and a **result**. Inspect the definition on your system:

```bash
ros2 interface show nav2_msgs/action/NavigateToPose
```

In Humble the definition is expected to look like this (confirm with the command):

```text
#goal definition
geometry_msgs/PoseStamped pose
string behavior_tree
---
#result definition
std_msgs/Empty result
---
#feedback definition
geometry_msgs/PoseStamped current_pose
builtin_interfaces/Duration navigation_time
builtin_interfaces/Duration estimated_time_remaining
int16 number_of_recoveries
float32 distance_remaining
```

The next unit sends goals and uses the feedback and result in detail. For now: the goal is a pose in a frame (normally `map`); the feedback tells you how far the robot still is from the goal and how many recoveries have happened; the **final status** of the action (succeeded, aborted or cancelled) tells you how it ended.

---

## 9. Observe the planner and controller with ROS2 tools

In **Terminal 4**:

```bash
ros2 action list -t
ros2 action info /compute_path_to_pose
ros2 action info /follow_path
ros2 action info /navigate_to_pose
ros2 topic list | grep -i -E "plan|goal|cmd_vel"
ros2 topic info /plan
ros2 interface show nav2_msgs/action/ComputePathToPose
ros2 interface show nav2_msgs/action/FollowPath
```

What you should find (expected; not run by the author): the actions `/navigate_to_pose`, `/compute_path_to_pose`, `/follow_path` and others; the topics `/plan` (a `nav_msgs/msg/Path`), `/goal_pose`, `/cmd_vel_nav` and `/cmd_vel`; and the DWB local planner's topics such as `/local_plan`. `ros2 action info` shows each action's servers and clients: for `/follow_path` the server is `controller_server` and the client is `bt_navigator`.

### Plan without moving: call the planner directly

The planner can be asked for a path without sending the robot anywhere. Use a goal in the map frame, for example the east side of the doorway, `(4.5, 0.95)`:

```bash
ros2 action send_goal /compute_path_to_pose nav2_msgs/action/ComputePathToPose "{goal: {header: {frame_id: map}, pose: {position: {x: 4.5, y: 0.95, z: 0.0}, orientation: {x: 0.0, y: 0.0, z: 0.0, w: 1.0}}}, use_start: false}"
```

- `goal` is a `PoseStamped`: its `frame_id` is `map`, its position the target and its orientation the final heading. The quaternion `(0, 0, 0, 1)` means "facing +x" (no rotation).
- `use_start: false` tells the planner to start from the robot's current pose (the interface also has an optional `start` pose and a `planner_id`; leave them out unless you need them).
- The **result** contains the path (`nav_msgs/msg/Path`) and the planning time. Because the path array is long, the output is long; the planned path is also shown in RViz2.

(The goal fields are from the `ComputePathToPose` definition as expected for Humble; confirm with `ros2 interface show`.)

## 10. Visualise paths and motion in RViz2

In RViz2 (the Nav2 default view contains most of these):

- **Path display** on `/plan`: the global path, a line from the robot to the goal.
- **Path display** on `/local_plan` (if your controller publishes it): the short-term trajectory the controller has chosen.
- The **costmaps** and the **footprint** (Unit 3), the **laser scan** and the **robot model**.
- The **2D Pose Estimate** and **Nav2 Goal** tools in the toolbar: the first sets the localisation pose, the second sends a goal (Unit 5 covers it).

## 10A. Code: ask the planner for a path

Section 9 called the planner with a long `ros2 action send_goal` command. The package version does the same job by place name, and **summarises the path** so that you can reason about it: how many poses, how long, and how much longer than the straight line.

### `config/lab_places.yaml`: named places

The goals of the lab in the map frame (the table of Unit 5, section 3) kept in one file, plus the route used in Unit 6. Create `config/lab_places.yaml`:

```yaml
# Named places in the MAP frame (metres, radians) for the Module 3 lab, for a map
# built from the default spawn (-3.0, 0.5). map = world + (3.0, -0.5).
places:
  start:           {x: 0.0, y: 0.0,   yaw: 0.0}
  east_of_doorway: {x: 4.5, y: 0.95,  yaw: 0.0}
  east_room_south: {x: 6.0, y: -1.0,  yaw: -1.5708}
  west_room_north: {x: 1.0, y: 1.9,   yaw: 3.1416}

# The route followed by "ros2 run amr_sim follow_route"
route: [east_of_doorway, east_room_south, west_room_north, start]
```

### `amr_sim/plan_only.py`

```python
import math
import sys

import rclpy
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import ComputePathToPose
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.utilities import remove_ros_args

from amr_sim.goal_math import load_places, path_length, yaw_to_quaternion


class PlanOnly(Node):
    """Ask the planner for a path to a goal and describe it, without moving the robot."""

    def __init__(self):
        super().__init__('plan_only')
        share = get_package_share_directory('amr_sim')
        self.declare_parameter('places_file', share + '/config/lab_places.yaml')
        self.client = ActionClient(self, ComputePathToPose, 'compute_path_to_pose')

    def plan(self, x, y, yaw):
        goal = ComputePathToPose.Goal()
        goal.goal = PoseStamped()
        goal.goal.header.frame_id = 'map'
        goal.goal.header.stamp = self.get_clock().now().to_msg()
        goal.goal.pose.position.x = x
        goal.goal.pose.position.y = y
        qx, qy, qz, qw = yaw_to_quaternion(yaw)
        goal.goal.pose.orientation.x = qx
        goal.goal.pose.orientation.y = qy
        goal.goal.pose.orientation.z = qz
        goal.goal.pose.orientation.w = qw
        goal.use_start = False                      # plan from the robot's current pose
        send_future = self.client.send_goal_async(goal)
        rclpy.spin_until_future_complete(self, send_future)
        handle = send_future.result()
        if not handle.accepted:
            return None
        result_future = handle.get_result_async()
        rclpy.spin_until_future_complete(self, result_future)
        return result_future.result().result


def main(args=None):
    rclpy.init(args=args)
    node = PlanOnly()
    words = remove_ros_args(sys.argv)[1:]
    try:
        places, _route = load_places(node.get_parameter('places_file').value)
        if len(words) == 1:
            x, y, yaw = places[words[0]]
        elif len(words) == 3:
            x, y, yaw = (float(w) for w in words)
        else:
            raise ValueError('give a place name, or X Y YAW')
    except (ValueError, KeyError) as error:
        print(f'error: {error}\nusage: ros2 run amr_sim plan_only NAME | X Y YAW')
        node.destroy_node()
        rclpy.shutdown()
        sys.exit(2)
    node.get_logger().info('Waiting for the compute_path_to_pose action server ...')
    node.client.wait_for_server()
    result = node.plan(x, y, yaw)
    if result is None or not result.path.poses:
        print('The planner returned no path (goal rejected or no valid route).')
        code = 1
    else:
        points = [(p.pose.position.x, p.pose.position.y) for p in result.path.poses]
        length = path_length(points)
        straight = math.hypot(points[-1][0] - points[0][0], points[-1][1] - points[0][1])
        seconds = result.planning_time.sec + result.planning_time.nanosec / 1e9
        print(f'path poses      : {len(points)}')
        print(f'start -> end    : ({points[0][0]:.2f}, {points[0][1]:.2f}) -> ({points[-1][0]:.2f}, {points[-1][1]:.2f})')
        print(f'path length     : {length:.2f} m')
        print(f'straight line   : {straight:.2f} m   (ratio {length / straight:.2f})' if straight > 0 else 'straight line   : 0 m')
        print(f'planning time   : {seconds * 1000:.0f} ms')
        code = 0
    node.destroy_node()
    rclpy.shutdown()
    sys.exit(code)


if __name__ == '__main__':
    main()
```

Add to the `entry_points` of `setup.py`:

```python
            'plan_only = amr_sim.plan_only:main',
```

```bash
# Terminal 4, with Nav2 running and the robot localised (rebuild after adding the files)
ros2 run amr_sim plan_only east_of_doorway --ros-args -p use_sim_time:=true
ros2 run amr_sim plan_only 4.5 0.95 0.0 --ros-args -p use_sim_time:=true        # the same goal by coordinates
```

What it does: it builds a `ComputePathToPose` goal in the `map` frame (`use_start: false`, so the path starts from the robot's current pose), waits for the planner's result, then prints the number of poses in the path, its start and end, its **length** (the sum of the distances between consecutive poses), the straight-line distance and their ratio, and the planning time. The robot does not move. A ratio close to 1 means a nearly straight route; a large ratio means the planner went around something. `go_to` in Unit 5 uses the same place file.

**Format of the output** (the numbers are **invented** to show the format; yours will differ):

```text
path poses      : 112
start -> end    : (0.00, 0.00) -> (4.50, 0.95)
path length     : 4.73 m
straight line   : 4.60 m   (ratio 1.03)
planning time   : 12 ms
```

Use it to compare routes: plan to `west_room_north` and to `east_room_south`, and ask why the ratios differ (the doorway forces a detour); plan to a place in the gap beside `pillar_2` and note whether you get a path at all.

> **Code status.** The Python files were syntax-checked, and their logic (argument parsing, file loading, calculations) was tested on a computer with the ROS2 libraries replaced by stand-ins. They were **not run with ROS2, Gazebo or Nav2**: expect to debug on the first real run.

---

## 11. Step-by-step practical activity: send a goal and observe

**Purpose.** Plan a path to a goal, send the goal, and observe the path and the robot's movement.

**Prerequisites.** Nav2 running; the robot localised at the start (map origin, facing +x); RViz2 with the path displays; no other commander publishing `/cmd_vel`.

1. **Terminal 4:** plan only. Run the `compute_path_to_pose` command of section 9 for the goal `(4.5, 0.95)`.
2. **Prediction.** Before looking at RViz2, sketch the path you expect from the start to the east side of the doorway. (Expected: north-east, passing through the middle of the 0.9 m doorway, because the cost is lowest there.)
3. Look at the `/plan` display. Compare it with your sketch. Note whether the path is in the middle of the doorway or hugs a side.
4. **Send the goal.** In RViz2 click **Nav2 Goal** in the toolbar, click the goal position on the map (the east side of the doorway), and drag to set the heading (facing east, +x). (Unit 5 explains the goal in detail and shows how to send it from the command line.)
5. **Observe** for the whole run:
   - the **path** (`/plan`) and, if shown, the **local plan**;
   - the **robot**: does it turn toward the path first, drive, slow down for the doorway and stop near the goal?
   - **Terminal 4:** `ros2 topic echo /cmd_vel` (stop with Ctrl+C): the linear and angular velocities over time;
   - the **Nav2 terminal**: messages about the goal, planning or recoveries.
6. Compare the final robot pose with the goal. The default tolerance is about 0.25 m and 0.25 rad.
7. **Observe an avoidance.** Spawn the Module 3 `obstacle_box` on the path (for example `-x -1.5 -y 1.45 -z 0.15`, as in Unit 3) before sending a goal through the west room, and watch how the local costmap, the local plan and the robot react. Remove it afterwards with the `delete_entity` service.

**Expected observations and verification (illustrative).** The planned path runs from the start through the doorway to the goal, keeping away from the wall ends. The robot turns, drives at a moderate speed (below the 0.26 m/s default limit), slows near the goal and stops within the tolerance; `/cmd_vel` shows forward speeds and small turning speeds, falling to zero at the goal. With the box present the local plan bends around it, or the robot waits or runs a recovery if no way around exists.

> **No result is claimed here.** The author has not run Nav2; the observations describe what a working system is expected to do.

---

## 12. Troubleshooting

| Symptom | Likely cause | Remedy |
|---|---|---|
| **no valid path**: the planner reports that it failed to generate a path (for example a message that the planning algorithm failed to produce a valid path) | the goal is inside an obstacle or too close to one; no connected free route; the start is inside forbidden cells (a bad localisation); a gap narrower than `2 × robot_radius` | choose a goal in clear space; check the costmap in RViz2; check the localisation; check the radius and inflation |
| **blocked route**: the robot stops, waits or spins | an obstacle (a new box) makes the path impassable; recoveries run | clear the obstacle; let the recoveries finish; the goal is aborted if they fail |
| **controller failure**: the robot does not follow the path, or the controller reports failing to make progress | motion limits too high for the robot; the robot is stuck against something; wrong `cmd_vel` subscriber; a controller that is not active | check `ros2 topic info /cmd_vel -v`; compare the limits with the robot; check `ros2 lifecycle get /controller_server` |
| the robot oscillates or swings wide | limits and acceleration inconsistent with the robot; localisation jumps | keep the default limits at first; check the pose estimate |
| the robot drives into walls | a wrong robot radius or frame; a localisation error | check the footprint in RViz2; check that the scan lies on the map walls |
| **missing transforms**: the controller or costmaps report that they cannot transform | `map → odom` missing; wrong frame names; time mismatch | `tf2_echo map base_link`; `use_sim_time` |
| the robot does not move at all although the goal is accepted | `/cmd_vel` has the wrong subscriber, or another publisher overrides Nav2 | `ros2 topic info /cmd_vel -v`; stop other commanders |
| the path is far from the expected one | the costmap differs from what you assumed (inflation); the goal position or frame is wrong | look at the global costmap; check the goal's frame |

## 13. Common mistakes

- Blaming the controller for a failure that is in the planning (no route) or the costmap (a closed gap).
- Looking at the global path to judge the robot's local behaviour, or the reverse.
- Setting speed limits above what the robot can do.
- Sending a goal inside a wall or very close to one.
- Forgetting that the planned path stays in the middle of free space, away from walls, which may differ from the straight line you imagined.
- Leaving another commander running while Nav2 drives.

## 14. Recap

- A **path** is a list of poses in the map frame; it says where to go, not how fast.
- The **planner server** plans a global path on the **global costmap**; the **controller server** follows it with velocity commands computed from the **local costmap**, at a high rate.
- A goal reaches the **BT navigator**, which calls the planner (`compute_path_to_pose`) and the controller (`follow_path`), and runs recoveries if needed.
- The goal checker and progress checker decide success and being stuck; motion limits must match the robot.
- `NavigateToPose` is the goal action: goal pose, feedback (distance remaining, recoveries) and a final status.
- Observe with `ros2 action list`, `ros2 topic echo /cmd_vel`, `compute_path_to_pose` and the path displays in RViz2.

## 15. Knowledge check

1. What is the difference between global path planning and local motion control?
2. Which costmap does each server use, and in which frame?
3. What does the controller server do at every cycle?
4. What are the goal checker and the progress checker for?
5. Name two reasons why the planner might find no valid path to a goal.
6. How can you ask for a path without moving the robot?

**Answers.** (1) planning finds the whole route on the global map once (and again when needed); control decides the velocity moment by moment while following it and avoiding obstacles; (2) the planner uses the global costmap (`map` frame), the controller the local costmap (`odom` frame); (3) it reads the pose, takes the path ahead, evaluates candidate velocity commands against the path and the local costmap, and publishes the best one; (4) the goal checker decides whether the goal is reached within tolerance, the progress checker decides whether the robot is stuck; (5) the goal is inside or too near an obstacle; no connected free route; a gap narrower than the robot; a wrong start pose; (6) send a goal to the `compute_path_to_pose` action.

---

## References

- ROS2 Humble documentation: https://docs.ros.org/en/humble/
- Nav2 documentation: https://docs.nav2.org/
- Nav2 getting started: https://docs.nav2.org/getting_started/index.html
- Nav2 configuration guide: https://docs.nav2.org/configuration/index.html
- Nav2 concepts: https://docs.nav2.org/concepts/index.html
- Nav2 repository: https://github.com/ros-navigation/navigation2
- REP 105 (coordinate frames for mobile platforms): https://www.ros.org/reps/rep-0105.html
- Nav2 planner server: https://docs.nav2.org/configuration/packages/configuring-planner-server.html
- Nav2 controller server: https://docs.nav2.org/configuration/packages/configuring-controller-server.html
- Nav2 navfn planner: https://docs.nav2.org/configuration/packages/configuring-navfn.html
- Nav2 DWB controller: https://docs.nav2.org/configuration/packages/dwb-params/controller.html
- Nav2 BT navigator: https://docs.nav2.org/configuration/packages/configuring-bt-navigator.html

> The links above were not re-checked by the author while preparing this material. Confirm them before publishing.

