# Waypoint Navigation and Integrated Nav2 Workflow

## Learning objectives

After working through this reading you will be able to:

- explain what **waypoint navigation** means and how it differs from sending a single navigation goal;
- describe the role of the Nav2 **waypoint follower** and how it relates to the `NavigateToPose` action;
- represent a sequence of navigation targets;
- explain waypoint **task execution** conceptually and configure and use the waypoint follower;
- monitor progress, identify failures between waypoints, and decide whether to continue or stop after a failed waypoint;
- create and execute a simple waypoint route in a known simulated environment and verify each waypoint;
- apply a systematic troubleshooting workflow covering localisation, transforms, costmaps, planning, control and waypoint execution;
- combine the concepts of Units 1 to 5 in an integration exercise and summarise the complete autonomous-navigation pipeline.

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

- Everything from Units 1 to 5: Nav2 running and ready, the robot localised, single goals working.
- The Module 3 `obstacle_box` model, for the disturbance test of the integration exercise.
- Packages: the waypoint follower is part of Nav2 (`nav2_waypoint_follower`).
- Python helper files from Unit 5 (`goal_math.py`), plus the route script of this unit.

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, goal positions and file names are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

This module does **not** add map creation, robot modelling, world construction or multi-robot navigation. The exercise uses only what the earlier units established.

---

## 1. Introduction and motivation

Real tasks are rarely "go to one place". A patrol visits several points, a delivery goes to a pickup and then to a drop-off, an inspection stops at a list of locations. In Module 3 you wrote `route_basic.py` and `safe_route.py`: programs that followed a list of waypoints using only the odometry, in the odometry frame, with no map and no planning. They worked in the empty lab only because the route was designed by hand to avoid every obstacle, and they could not replan around a blocked doorway. With Nav2 the same idea becomes much more capable, because **each waypoint is a full navigation goal**: planned on the map, driven with obstacle avoidance and checked for success.

## 2. What waypoint navigation means

**Waypoint navigation** is following an **ordered list of goal poses**, one after another. The robot navigates to the first, then the second, and so on.

| | **Single goal** (`NavigateToPose`) | **Waypoint route** (`FollowWaypoints`) |
|---|---|---|
| Input | one pose | an ordered list of poses |
| Who sequences? | you (a person or a script) | the waypoint follower |
| Progress report | distance remaining for that goal | which waypoint is current |
| If one goal fails | you decide what to do next | the follower's `stop_on_failure` setting decides |
| Typical use | go to a place | patrol, deliveries, inspection routes |

## 3. The waypoint follower

The **waypoint follower** is a Nav2 server (node `waypoint_follower`) with the action **`follow_waypoints`**, of type `nav2_msgs/action/FollowWaypoints`. You send it the list; for each waypoint it:

1. sends a `NavigateToPose` goal to the BT navigator and waits for the result;
2. if the waypoint was reached, performs the **task** configured for waypoints (by default a short pause), then moves to the next one;
3. if the waypoint failed, either stops or records it as missed and continues, depending on `stop_on_failure`.

```text
 route (list of poses) ──► waypoint follower ──┐
                                                │ for each waypoint:  NavigateToPose goal
                                                ▼
                                         BT navigator ──► planner ──► controller ──► robot
                                                │
                              result (reached / failed) ◄┘      then: wait at waypoint, next
```

So waypoint navigation is built **on top of** `NavigateToPose`: everything you learned about single goals (frames, tolerances, valid positions, success and failure) applies to every waypoint. (Nav2 also has a `NavigateThroughPoses` action that plans one path through several poses; it is a different mechanism and is not used here.)

Inspect the interface on your system:

```bash
ros2 action list -t
ros2 action info /follow_waypoints
ros2 interface show nav2_msgs/action/FollowWaypoints
```

In Humble the definition is expected to be (confirm with the command):

```text
#goal definition
geometry_msgs/PoseStamped[] poses
---
#result definition
int32[] missed_waypoints
---
#feedback definition
uint32 current_waypoint
```

- **goal:** the list of poses (each a `PoseStamped`, normally in the `map` frame);
- **feedback:** the index of the waypoint currently being pursued;
- **result:** the indices of waypoints that were **missed** (could not be reached). An empty list means every waypoint succeeded.

## 4. Representing a route

A route is simply a list of poses. For the lab, a loop through both rooms, in the **map** frame:

| # | Waypoint | Map `(x, y)` | Heading | Quaternion `(x, y, z, w)` |
|---|---|---|---|---|
| 0 | east of the doorway | (4.50, 0.95) | east (0) | (0, 0, 0, 1) |
| 1 | east room, south | (6.00, −1.00) | south (−π/2) | (0, 0, −0.7071, 0.7071) |
| 2 | west room, north | (1.00, 1.90) | west (π) | (0, 0, 1, 0) |
| 3 | back at the start | (0.00, 0.00) | east (0) | (0, 0, 0, 1) |

The places are the ones from Unit 5 (converted from the Gazebo world with `map = world + (3.0, −0.5)`). Waypoints 0 and 1 reproduce the route of the Module 3 `route_basic.py` (there given in the odometry frame as `(6.0, 0.95)` and `(6.0, −1.0)`, which coincides with the map frame at the start); the others return the robot to the west room and to the start. The route passes the doorway twice; the waypoints are at least 0.55 m from the nearest walls. Indices count from 0.

## 5. Task execution at a waypoint

The follower can run a **task** when a waypoint is reached, through a **task executor plugin**. The default is a simple wait (`wait_at_waypoint`, with a pause in milliseconds). Other plugins exist (for example to take a photo or wait for an input), but they are not needed here. Conceptually: *reach the waypoint, do the task (here: pause), continue.*

## 6. Configure the waypoint follower

The settings are in the `waypoint_follower` section of the Nav2 parameter file. A typical default excerpt (illustrative; confirm in your `~/nav2_config/nav2_params.yaml`):

```yaml
waypoint_follower:
  ros__parameters:
    loop_rate: 20
    stop_on_failure: false
    waypoint_task_executor_plugin: "wait_at_waypoint"
    wait_at_waypoint:
      plugin: "nav2_waypoint_follower::WaitAtWaypoint"
      enabled: True
      waypoint_pause_duration: 200
```

| Parameter | Meaning |
|---|---|
| `stop_on_failure` | `false`: if a waypoint fails, record it as missed and go on; `true`: stop the route at the first failure |
| `waypoint_task_executor_plugin` | which task plugin runs at each waypoint |
| `wait_at_waypoint` → `waypoint_pause_duration` | the pause at each waypoint, in milliseconds |
| `wait_at_waypoint` → `enabled` | whether the pause is active |
| `loop_rate` | how often the follower checks progress (Hz) |

Changing the file requires **restarting Nav2** to take effect. In this unit the default `stop_on_failure: false` is used first; the integration exercise tests both settings.

**Continue or stop?** Choose by the task:

- **Continue** (`false`) when waypoints are independent: a patrol that should visit what it can. Check the missed list afterwards.
- **Stop** (`true`) when later waypoints depend on earlier ones: a delivery where the robot must not go to the drop-off after failing to pick up.

---

## 7. Send a route

### From the command line

```bash
# Terminal 4
ros2 action send_goal /follow_waypoints nav2_msgs/action/FollowWaypoints "{poses: [{header: {frame_id: map}, pose: {position: {x: 4.5, y: 0.95, z: 0.0}, orientation: {x: 0.0, y: 0.0, z: 0.0, w: 1.0}}}, {header: {frame_id: map}, pose: {position: {x: 6.0, y: -1.0, z: 0.0}, orientation: {x: 0.0, y: 0.0, z: -0.7071, w: 0.7071}}}, {header: {frame_id: map}, pose: {position: {x: 1.0, y: 1.9, z: 0.0}, orientation: {x: 0.0, y: 0.0, z: 1.0, w: 0.0}}}, {header: {frame_id: map}, pose: {position: {x: 0.0, y: 0.0, z: 0.0}, orientation: {x: 0.0, y: 0.0, z: 0.0, w: 1.0}}}]}" --feedback
```

The goal is the list `poses`, one `PoseStamped` per waypoint, in the order of the table in section 4. The command prints the feedback (the current waypoint) and the final status. (The command was assembled from the expected action definition and **not run**.)

### From a Python script

A script makes the route easier to edit and the result easier to check. Save as `follow_route.py` in the folder that contains `goal_math.py` (Unit 5):

```python
import rclpy
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import FollowWaypoints
from rclpy.action import ActionClient
from rclpy.node import Node

from goal_math import yaw_to_quaternion

# The route, in the map frame: (x, y, yaw) in metres and radians
ROUTE = [
    (4.5, 0.95, 0.0),        # east of the doorway
    (6.0, -1.0, -1.5708),    # east room, south
    (1.0, 1.9, 3.1416),      # west room, north
    (0.0, 0.0, 0.0),         # back at the start
]


class RouteFollower(Node):

    def __init__(self):
        super().__init__('route_follower')
        self.client = ActionClient(self, FollowWaypoints, 'follow_waypoints')

    def make_pose(self, x, y, yaw):
        pose = PoseStamped()
        pose.header.frame_id = 'map'
        pose.header.stamp = self.get_clock().now().to_msg()
        pose.pose.position.x = x
        pose.pose.position.y = y
        qx, qy, qz, qw = yaw_to_quaternion(yaw)
        pose.pose.orientation.x = qx
        pose.pose.orientation.y = qy
        pose.pose.orientation.z = qz
        pose.pose.orientation.w = qw
        return pose

    def on_feedback(self, feedback_msg):
        index = feedback_msg.feedback.current_waypoint
        self.get_logger().info(f'  heading for waypoint {index}')

    def run(self):
        goal = FollowWaypoints.Goal()
        goal.poses = [self.make_pose(x, y, yaw) for x, y, yaw in ROUTE]
        self.get_logger().info(f'Sending a route of {len(goal.poses)} waypoints')
        send_future = self.client.send_goal_async(goal, feedback_callback=self.on_feedback)
        rclpy.spin_until_future_complete(self, send_future)
        handle = send_future.result()
        if not handle.accepted:
            self.get_logger().error('The route was rejected')
            return
        result_future = handle.get_result_async()
        rclpy.spin_until_future_complete(self, result_future)
        outcome = result_future.result()
        missed = list(outcome.result.missed_waypoints)
        if outcome.status == GoalStatus.STATUS_SUCCEEDED and not missed:
            self.get_logger().info('Route finished: every waypoint was reached.')
        else:
            self.get_logger().warn(f'Route ended with status {outcome.status}; missed waypoints: {missed}')


def main(args=None):
    rclpy.init(args=args)
    node = RouteFollower()
    node.get_logger().info('Waiting for the follow_waypoints action server ...')
    node.client.wait_for_server()
    node.run()
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
```

```bash
python3 follow_route.py --ros-args -p use_sim_time:=true
```

What it does: it builds the four poses (the quaternion comes from the yaw), sends them as one `FollowWaypoints` goal, prints which waypoint is current, and at the end reports whether every waypoint was reached or lists the **missed waypoints**. (The syntax was checked; the script was **not run** with ROS2 or Nav2.)

*Optional.* RViz2's Navigation2 panel has a **Waypoint** mode in which you click several goal poses and then start the route; the Nav2 Python interface `nav2_simple_commander` also offers `followWaypoints`. Neither is needed for this module.

## 7A. Code: a route from a file, with a timing report

The `follow_route.py` of section 7 had the route written inside the script. The package version reads the route from `config/lab_places.yaml` (the `route:` list, shown in Unit 4), so that you change the route by editing a list of names, and it prints a **report of the time spent on each waypoint**.

### `amr_sim/follow_route.py`

```python
import sys

import rclpy
from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import FollowWaypoints
from rclpy.action import ActionClient
from rclpy.node import Node

from amr_sim.goal_math import load_places, yaw_to_quaternion


def format_report(names, switch_times, finish_time, missed):
    """Table of how long the robot spent heading for each waypoint.

    switch_times[i] is the time (s) when waypoint i became the current one.
    """
    lines = ['Waypoint report', f'  {"#":>2}  {"waypoint":18} {"time (s)":>9}  result']
    for index, name in enumerate(names):
        if index not in switch_times:
            lines.append(f'  {index:>2}  {name:18} {"-":>9}  never started')
            continue
        end = switch_times.get(index + 1, finish_time)
        verdict = 'MISSED' if index in missed else 'reached'
        lines.append(f'  {index:>2}  {name:18} {end - switch_times[index]:9.1f}  {verdict}')
    return '\n'.join(lines)


class RouteFollower(Node):

    def __init__(self):
        super().__init__('route_follower')
        share = get_package_share_directory('amr_sim')
        self.declare_parameter('places_file', share + '/config/lab_places.yaml')
        self.declare_parameter('route', '')            # comma-separated names; empty = the file's route
        self.client = ActionClient(self, FollowWaypoints, 'follow_waypoints')
        self.switch_times = {}
        self.t0 = None

    def now_s(self):
        return self.get_clock().now().nanoseconds / 1e9

    def make_pose(self, x, y, yaw):
        pose = PoseStamped()
        pose.header.frame_id = 'map'
        pose.header.stamp = self.get_clock().now().to_msg()
        pose.pose.position.x = x
        pose.pose.position.y = y
        qx, qy, qz, qw = yaw_to_quaternion(yaw)
        pose.pose.orientation.x = qx
        pose.pose.orientation.y = qy
        pose.pose.orientation.z = qz
        pose.pose.orientation.w = qw
        return pose

    def on_feedback(self, feedback_msg):
        index = feedback_msg.feedback.current_waypoint
        if index not in self.switch_times:
            self.switch_times[index] = self.now_s() - self.t0
            self.get_logger().info(f'  heading for waypoint {index}')

    def run(self, names, places):
        goal = FollowWaypoints.Goal()
        goal.poses = [self.make_pose(*places[name]) for name in names]
        self.get_logger().info(f'Sending a route of {len(goal.poses)} waypoints: {names}')
        self.t0 = self.now_s()
        send_future = self.client.send_goal_async(goal, feedback_callback=self.on_feedback)
        rclpy.spin_until_future_complete(self, send_future)
        handle = send_future.result()
        if not handle.accepted:
            self.get_logger().error('The route was rejected')
            return False
        result_future = handle.get_result_async()
        rclpy.spin_until_future_complete(self, result_future)
        outcome = result_future.result()
        missed = list(outcome.result.missed_waypoints)
        print(format_report(names, self.switch_times, self.now_s() - self.t0, missed))
        ok = outcome.status == GoalStatus.STATUS_SUCCEEDED and not missed
        self.get_logger().info('Route finished: every waypoint was reached.' if ok else
                               f'Route ended with status {outcome.status}; missed waypoints: {missed}')
        return ok


def main(args=None):
    rclpy.init(args=args)
    node = RouteFollower()
    try:
        places, file_route = load_places(node.get_parameter('places_file').value)
        text = node.get_parameter('route').value
        names = [n.strip() for n in text.split(',') if n.strip()] if text else file_route
        for name in names:
            if name not in places:
                raise ValueError(f'unknown place "{name}"')
        if not names:
            raise ValueError('the route is empty')
    except ValueError as error:
        print(f'error: {error}')
        node.destroy_node()
        rclpy.shutdown()
        sys.exit(2)
    node.get_logger().info('Waiting for the follow_waypoints action server ...')
    node.client.wait_for_server()
    ok = node.run(names, places)
    node.destroy_node()
    rclpy.shutdown()
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
```

Add to the `entry_points` of `setup.py`:

```python
            'follow_route = amr_sim.follow_route:main',
```

```bash
# Terminal 4, Nav2 running and the robot localised (rebuild after adding the file)
ros2 run amr_sim follow_route --ros-args -p use_sim_time:=true                                     # the route from the file
ros2 run amr_sim follow_route --ros-args -p use_sim_time:=true -p route:="start,east_of_doorway"   # another route, by name
```

What it does: it loads the places and the route, checks that every name exists, builds one `FollowWaypoints` goal, and sends it. While the route runs, each change of the feedback `current_waypoint` records the time at which that waypoint became the current one. At the end it prints the report and **exits with code 0 only if the action succeeded and no waypoint was missed**. The time of a waypoint is the time from when it became current to when the next one did (for the last, to the end), so it includes the pause at the waypoint.

**Format of the report** (invented numbers, with a made-up missed waypoint to show how a miss is displayed):

```text
Waypoint report
   #  waypoint            time (s)  result
   0  east_of_doorway         24.0  reached
   1  east_room_south         21.5  MISSED
   2  west_room_north         20.5  reached
   3  start                   18.0  reached
```

To test failure handling (Part B, step 9 of the integration exercise), add a fifth place to `lab_places.yaml`, for example `pillar_gap: {x: 6.725, y: 1.5, yaw: 0.0}`, and run `-p route:="east_of_doorway,pillar_gap,start"`; with `stop_on_failure: false` the report should show the gap as MISSED and the others as reached; with `true` the route should stop at it. These are expectations to test, not results.

> **Code status.** The Python files were syntax-checked, and their logic (argument parsing, file loading, calculations) was tested on a computer with the ROS2 libraries replaced by stand-ins. They were **not run with ROS2, Gazebo or Nav2**: expect to debug on the first real run.

## 8. Monitor the route and find failures

While the route runs:

```bash
# Terminal 4
ros2 action list -t
ros2 topic echo /plan --once --no-arr
ros2 topic echo /cmd_vel
```

and watch RViz2 (the path to the current waypoint, the costmaps, the robot) and the Nav2 terminal.

| Observation | Meaning |
|---|---|
| the feedback `current_waypoint` increases 0, 1, 2, 3 | the route advances |
| it stays at one value for a long time | the robot is stuck, or the waypoint is hard to reach |
| the result lists indices in `missed_waypoints` | those waypoints failed |
| the final status is `ABORTED` | with `stop_on_failure: true`, a waypoint failed and the route stopped; or the whole action failed |
| the final status is `SUCCEEDED` with an empty missed list | the route is complete |

Failures **between waypoints** are failures of single goals (Unit 5): no valid path, no progress, too many recoveries. Look at the Nav2 terminal and at RViz2 at the moment the feedback stalled, then apply the troubleshooting workflow of section 10.

---

## 9. Practical activity and integration exercise

### Part A: a simple waypoint route (about 15 minutes)

**Purpose.** Create and execute the route of section 4 and verify each waypoint.

1. **Terminal 1:** the simulation; **Terminal 2:** Nav2; **Terminal 3:** RViz2. The robot is localised at the start (Unit 5, section 4).
2. **Prediction:** write the expected sequence of rooms and the number of times the robot passes the doorway. (Expected: east room, east room south, back through the doorway to the west room north, then to the start: the doorway is crossed twice.)
3. **Terminal 4:** send the route with the script or the command.
4. Watch RViz2 and the feedback. Note the time each waypoint is reached.
5. After the run, check the result: the final status and the missed list.
6. Verify each waypoint: compare the robot's pose when each waypoint was reported reached with the waypoint (use `ros2 topic echo /amcl_pose --once` at the end, and `/ground_truth` converted to the map).

**Expected observations (illustrative).** The robot visits the four waypoints in order, pausing briefly at each; the feedback runs 0 to 3; the final status is `SUCCEEDED` and the missed list is empty. **A prediction to test, not a result.**

### Part B: the integration exercise (about 30 minutes)

This exercise combines the units. Record the evidence for each step in the **test table** at the end of this section.

| Step | Unit | What to do | Evidence to record |
|---|---|---|---|
| 1 | 2 | Start the simulation. Check the saved map, the scan, odometry, the LiDAR transform, the velocity interface and the clock (Unit 2, sections 3 and 5). | the real topic and frame names |
| 2 | 2 | Start Nav2 with `bringup_launch.py` and the parameter file; verify that all lifecycle nodes are `active [3]`. | the lifecycle states |
| 3 | 1 | Identify the architecture on the running system: the nodes, actions and topics of the identification table (Unit 1, Part B), and who publishes `/cmd_vel`. | the completed table |
| 4 | 3 | Observe the global and local costmaps; read the robot radius and inflation settings; note how the doorway, the corridor and the gap beside `pillar_2` appear. | the settings and your observations |
| 5 | 4 | Plan without moving: call `compute_path_to_pose` for `west_room_north`; look at `/plan`. | the path as seen in RViz2 |
| 6 | 5 | Verify the localisation (scan on the walls, `/amcl_pose` against `/ground_truth`) and send **one goal** from the command line with feedback. | the final status; the final pose error |
| 7 | 6 | Run the **waypoint route** (Part A). | status and missed list |
| 8 | 3, 4, 6 | **Disturbance.** While the robot drives from waypoint 1 to waypoint 2 (through the doorway to the west room), spawn the Module 3 box near the doorway approach (below). Watch the local costmap, the local plan and the robot. Remove the box. | what the robot did; whether the route finished |
| 9 | 5, 6 | **Failure injection.** Add a fifth waypoint in the gap beside `pillar_2` (map `(6.725, 1.50)`) and run the route twice, once with `stop_on_failure: false` and once with `true` (restart Nav2 after changing it). | the result and missed list in each case |
| 10 | all | Write the troubleshooting conclusions: what failed, at which layer, and why (section 10). | the filled table |

Commands for the disturbance (Terminal 5; the same box and commands as in Module 3 and Unit 3; the position is in Gazebo world coordinates, about `(1.5, 0.95)` in the map):

```bash
ros2 run gazebo_ros spawn_entity.py -entity block -file $(ros2 pkg prefix amr_sim)/share/amr_sim/models/obstacle_box/model.sdf -x -1.5 -y 1.45 -z 0.15
ros2 service call /delete_entity gazebo_msgs/srv/DeleteEntity "{name: 'block'}"
```

**Predictions to make before steps 8 and 9.** *Step 8:* the box adds obstacle cells to the local costmap; the controller steers around it if there is room, otherwise recoveries run; the route should still finish once the way is clear. *Step 9:* the planner cannot plan to the gap, so waypoint 4 is missed; with `stop_on_failure: false` the other waypoints are still reached and the missed list holds index 4; with `true` the route stops at the failure. **Test these; do not assume them.**

**Test table** (copy and fill in):

| Check | Result (pass / fail / not done) | Notes |
|---|---|---|
| prerequisites verified (map, scan, odometry, TF, `/cmd_vel`) | | |
| all Nav2 lifecycle nodes `active [3]` | | |
| localised (scan on map walls; `/amcl_pose` vs `/ground_truth`) | | |
| costmaps observed; radius and inflation noted | | |
| plan-only path looked sensible | | |
| single goal reached (status, final error) | | |
| waypoint route finished (status, missed list) | | |
| disturbance handled | | |
| failure injection: behaviour with `stop_on_failure` false / true | | |
| problems found and their layer | | |

> **No result is claimed here.** The author has not run Nav2 or the simulation; the exercise is designed so that you collect the evidence yourself.

## 9A. Code: the whole stack in one launch file

### `launch/autonomy.launch.py`

```python
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    launch_folder = os.path.join(get_package_share_directory('amr_sim'), 'launch')

    # 1. The simulation (not whole_system.launch.py: Nav2 must be the only publisher of /cmd_vel)
    simulation = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(launch_folder, 'bringup.launch.py')),
        launch_arguments={
            'gui': LaunchConfiguration('gui'),
            'verbose': LaunchConfiguration('verbose'),
        }.items(),
    )

    # 2. The Nav2 stack with the saved map. It starts a few seconds later so that Gazebo,
    #    the clock and the robot exist first.
    navigation = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(launch_folder, 'navigation.launch.py')),
        launch_arguments={
            'map': LaunchConfiguration('map'),
            'params': LaunchConfiguration('params'),
            'rviz': LaunchConfiguration('rviz'),
        }.items(),
    )

    return LaunchDescription([
        DeclareLaunchArgument('gui', default_value='true', description='false = no Gazebo window'),
        DeclareLaunchArgument('verbose', default_value='false', description='detailed Gazebo messages'),
        DeclareLaunchArgument('rviz', default_value='true', description='false = no RViz2'),
        DeclareLaunchArgument('map',
                              default_value=os.path.join(get_package_share_directory('amr_sim'), 'maps', 'lab_v1.yaml'),
                              description='Full path of the map YAML file'),
        DeclareLaunchArgument('params',
                              default_value=os.path.join(get_package_share_directory('amr_sim'), 'config', 'nav2_params.yaml'),
                              description='Nav2 parameter file'),
        simulation,
        TimerAction(period=10.0, actions=[navigation]),
    ])
```

What it does: it starts the simulation (`bringup.launch.py`, **not** `whole_system.launch.py`: Nav2 must be the only publisher of `/cmd_vel`) and, after a delay of 10 seconds so that Gazebo, the clock and the robot exist, the whole Nav2 stack with the saved map (`navigation.launch.py`, which also opens RViz2). The delay is a simple, adjustable safeguard against Nav2 starting before the simulation is ready; change `period` if your machine needs more or less.

```bash
# one command: Gazebo + the lab + the robot + Nav2 + RViz2
ros2 launch amr_sim autonomy.launch.py
ros2 launch amr_sim autonomy.launch.py gui:=false rviz:=false      # headless
```

> **Code status.** The launch file was executed once against stand-in launch modules to catch Python mistakes (wrong names, missing imports). It was **not launched with ROS2**; argument names of the files it includes (for example `slam_params_file`, `map`, `params_file`) must be confirmed with `ros2 launch <package> <file> --show-args`.

## 9B. The complete recipe: from the Module 3 robot to autonomous navigation

This is the whole chain of Modules 4 and 5 as one list of commands. Each line says in which unit it is explained. All paths are relative to `~/robot_ws/amr_ws/src/amr_sim/`; every terminal is sourced as in the prerequisites.

| Step | Command | Unit |
|---|---|---|
| 1. Add the new folders and files (the code of the units) | `mkdir -p config rviz maps` and copy the files | M4 U2 |
| 2. Build | `cd ~/robot_ws/amr_ws && colcon build --packages-select amr_sim && source install/setup.bash` | M4 U2 |
| 3. Map the lab | `ros2 launch amr_sim mapping.launch.py`, then `ros2 run amr_sim keyboard_drive` and `ros2 run amr_sim map_progress --ros-args -p use_sim_time:=true` | M4 U2–U3 |
| 4. Save the map | `tools/save_map.sh lab` | M4 U4 |
| 5. Check it | `ros2 run amr_sim map_check ~/maps/lab/lab_v1.yaml` | M4 U4 |
| 6. Install it in the package, rebuild | `tools/install_map.sh ~/maps/lab/lab_v1.yaml`, then step 2 again | M4 U4 |
| 7. Stop SLAM and everything else; load the map | `ros2 launch amr_sim map_server.launch.py` (a check; then stop it) | M4 U5 |
| 8. Make the Nav2 parameter file | `python3 tools/make_nav2_params.py` | M4 U6, M5 U2 |
| 9. Start everything | `ros2 launch amr_sim autonomy.launch.py` | M5 U2, U6 |
| 10. Check readiness | `ros2 run amr_sim nav_check --ros-args -p use_sim_time:=true` | M5 U2 |
| 11. Look at the costmaps | `ros2 run amr_sim costmap_stats --ros-args -p use_sim_time:=true` | M5 U3 |
| 12. Plan without moving | `ros2 run amr_sim plan_only east_of_doorway --ros-args -p use_sim_time:=true` | M5 U4 |
| 13. Drive to a goal | `ros2 run amr_sim go_to east_of_doorway --ros-args -p use_sim_time:=true` | M5 U5 |
| 14. Follow a route | `ros2 run amr_sim follow_route --ros-args -p use_sim_time:=true` | M5 U6 |

Step 9 uses `set_initial_pose`, so the robot is localised at the map origin without a click; if the robot did not spawn at the default pose, run `ros2 run amr_sim initial_pose --ros-args -p use_sim_time:=true -p x:=... -p y:=...` or use RViz2's *2D Pose Estimate*.

### The complete `setup.py` and `package.xml`

Compare your files with these (the Module 3 entries are kept):

```python
import os
from glob import glob
from setuptools import setup

package_name = 'amr_sim'


def package_files(folder):
    """Return (install_dir, [files]) pairs for every sub-folder of `folder` that holds files."""
    pairs = []
    for root, _dirs, files in os.walk(folder):
        if files:
            pairs.append((
                os.path.join('share', package_name, root),
                [os.path.join(root, f) for f in files],
            ))
    return pairs


setup(
    name=package_name,
    version='0.2.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.py')),
        (os.path.join('share', package_name, 'worlds'), glob('worlds/*.world')),
        (os.path.join('share', package_name, 'urdf'), glob('urdf/*')),
        (os.path.join('share', package_name, 'rviz'), glob('rviz/*.rviz')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
        (os.path.join('share', package_name, 'maps'), glob('maps/*.yaml') + glob('maps/*.pgm')),
    ] + package_files('models'),
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='student',
    maintainer_email='student@example.com',
    description='Simulation, mapping and navigation package for the scout robot',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            # Module 3: the simulation tools
            'box_square = amr_sim.box_square:main',
            'box_waypoints = amr_sim.box_waypoints:main',
            'spawn_client = amr_sim.spawn_client:main',
            'move_plan = amr_sim.move_plan:main',
            'keyboard_drive = amr_sim.keyboard_drive:main',
            'command_guard = amr_sim.command_guard:main',
            'odom_vs_truth = amr_sim.odom_vs_truth:main',
            'sensor_rates = amr_sim.sensor_rates:main',
            'scan_check = amr_sim.scan_check:main',
            'image_inspector = amr_sim.image_inspector:main',
            'frame_inspector = amr_sim.frame_inspector:main',
            'safe_route = amr_sim.safe_route:main',
            # Module 4: SLAM and maps
            'map_check = amr_sim.map_check:main',
            'map_stats = amr_sim.map_stats:main',
            'map_progress = amr_sim.map_progress:main',
            'initial_pose = amr_sim.initial_pose:main',
            # Module 5: navigation
            'nav_check = amr_sim.nav_check:main',
            'costmap_stats = amr_sim.costmap_stats:main',
            'plan_only = amr_sim.plan_only:main',
            'go_to = amr_sim.go_to:main',
            'follow_route = amr_sim.follow_route:main',
        ],
    },
)
```

```xml
<?xml version="1.0"?>
<?xml-model href="http://download.ros.org/schema/package_format3.xsd" schematypens="http://www.w3.org/2001/XMLSchema"?>
<package format="3">
  <name>amr_sim</name>
  <version>0.2.0</version>
  <description>Simulation, mapping and navigation package for the scout robot</description>
  <maintainer email="student@example.com">student</maintainer>
  <license>Apache-2.0</license>

  <!-- Module 3: the simulation -->
  <exec_depend>rclpy</exec_depend>
  <exec_depend>geometry_msgs</exec_depend>
  <exec_depend>nav_msgs</exec_depend>
  <exec_depend>sensor_msgs</exec_depend>
  <exec_depend>std_srvs</exec_depend>
  <exec_depend>gazebo_msgs</exec_depend>
  <exec_depend>tf2_ros_py</exec_depend>
  <exec_depend>python3-numpy</exec_depend>
  <exec_depend>ament_index_python</exec_depend>
  <exec_depend>launch</exec_depend>
  <exec_depend>launch_ros</exec_depend>
  <exec_depend>gazebo_ros</exec_depend>
  <exec_depend>gazebo_plugins</exec_depend>
  <exec_depend>robot_state_publisher</exec_depend>
  <exec_depend>xacro</exec_depend>
  <exec_depend>rviz2</exec_depend>
  <exec_depend>joint_state_publisher_gui</exec_depend>

  <!-- Module 4: SLAM and maps -->
  <exec_depend>slam_toolbox</exec_depend>
  <exec_depend>nav2_map_server</exec_depend>
  <exec_depend>nav2_lifecycle_manager</exec_depend>
  <exec_depend>python3-yaml</exec_depend>

  <!-- Module 5: navigation -->
  <exec_depend>nav2_bringup</exec_depend>
  <exec_depend>nav2_amcl</exec_depend>
  <exec_depend>nav2_msgs</exec_depend>
  <exec_depend>action_msgs</exec_depend>
  <exec_depend>lifecycle_msgs</exec_depend>

  <test_depend>ament_copyright</test_depend>

  <export>
    <build_type>ament_python</build_type>
  </export>
</package>
```

### The package at the end of Module 5

```text
amr_sim/
├── config/       slam_params.yaml, nav2_params.yaml (generated), lab_places.yaml
├── launch/       bringup, whole_system, room, state_pub, rviz_view, my_world (Module 3)
│                 slam, mapping, map_server, localization (Module 4)
│                 navigation, autonomy (Module 5)
├── maps/         lab_v1.yaml, lab_v1.pgm
├── rviz/         robot.rviz (Module 3), slam.rviz, nav.rviz
├── tools/        save_map.sh, install_map.sh, make_nav2_params.py, inflation_table.py
├── urdf/, worlds/, models/                     (Module 3)
└── amr_sim/      Module 3 nodes (keyboard_drive, command_guard, odom_vs_truth, ...)
                  map_stats, map_progress, map_check, goal_math, initial_pose        (Module 4)
                  nav_check, costmap_stats, plan_only, go_to, follow_route           (Module 5)
```

With these files and the commands of the table, a student can build, from the Module 3 robot in the lab, **a complete navigation stack for a differential-drive robot**: SLAM to make the map, a saved map, localisation with AMCL, costmaps, a planner and controller, single goals, and waypoint routes, each with a tool that checks that layer. All of it is **untested on ROS2**: treat the first real run as the test, and use `nav_check` and the troubleshooting workflow below to find what to fix.

---

## 10. A systematic troubleshooting workflow

Work from the bottom of the pipeline upward, and stop at the first layer that fails. Each layer depends on the ones below it.

| Layer | Question | Check | Typical symptom if it fails |
|---|---|---|---|
| 1. simulation and clock | Is the simulation running with simulated time? | `ros2 topic echo /clock --once`; `use_sim_time` everywhere | warnings about old or future messages |
| 2. sensors and robot | Are the scan, odometry and the velocity interface present? | `ros2 topic hz /scan`; `ros2 topic hz /odom`; `ros2 topic info /cmd_vel -v` | empty costmaps; no motion |
| 3. transforms and localisation | Does `map → odom → base_link → lidar_link` exist, and is the pose right? | `tf2_echo map base_link`; `view_frames`; scan on the map walls | timeouts waiting for transforms; the robot drives into walls |
| 4. the stack | Are all nodes active, and do the actions exist? | `ros2 lifecycle get ...`; `ros2 action list -t` | goals never start |
| 5. costmaps | Do they show the walls and the obstacles? Are the frames and radius right? | RViz2; `costmap_summary.py`; `ros2 param get` | closed doorways; missing obstacles; stale obstacles |
| 6. planning | Does the planner find a path? | `compute_path_to_pose`; `/plan` | *no valid path* |
| 7. control | Does the robot follow the path? | `/local_plan`; `ros2 topic echo /cmd_vel`; limits | no progress; oscillation |
| 8. the goal | Is the goal valid, in the map frame, with a unit quaternion? | the goal table (Unit 5, section 8); the feedback | aborted at once; invalid goal |
| 9. the route | Which waypoint failed, and does `stop_on_failure` match the task? | `current_waypoint`; `missed_waypoints` | a route that stops or skips waypoints |

Two habits make this fast: **change one thing at a time**, and **compare what a layer believes with what is true** (in the simulation, `/ground_truth` and the lab layout give you the truth).

## 11. Common mistakes

- Debugging the controller when the localisation is wrong, or the planner when the costmap closed the doorway.
- Choosing waypoints near walls or in the gap beside `pillar_2` and expecting success.
- Using `stop_on_failure` without thinking about whether later waypoints depend on earlier ones.
- Changing the waypoint follower's parameters without restarting Nav2.
- Judging the route by eye; read the final status and the missed list.
- Starting the Module 3 safety launch file, or a teleoperation program, while Nav2 drives.

## 12. The complete autonomous-navigation pipeline

```text
  SLAM (Module 4)              ──►  saved map  lab_v1.pgm / .yaml
        │
        ▼
  map server  +  AMCL          ──►  /map  and  map → odom           (localisation)
        │
        ▼
  goal or route                ──►  navigate_to_pose / follow_waypoints   (BT navigator, waypoint follower)
        │
        ▼
  planner server  (global costmap)   ──►  /plan
        │
        ▼
  controller server  (local costmap) ──►  cmd_vel_nav ──► velocity smoother ──► /cmd_vel
        │
        ▼
  the robot (Module 3 scout in Gazebo)  ──►  moves; odometry and the LiDAR close the loop
```

Every layer of the pipeline was introduced in one unit: architecture (1), prerequisites and bringup (2), costmaps (3), planning and control (4), goals (5), routes and the whole workflow (6).

## 13. Recap

- **Waypoint navigation** follows an ordered list of goals; the **waypoint follower** (`follow_waypoints`, `FollowWaypoints`) sends each waypoint to the BT navigator as a `NavigateToPose` goal.
- The goal is a list of `PoseStamped` in the map frame; the feedback is the current waypoint; the result lists the **missed** waypoints.
- A task (by default a short pause) runs at each waypoint; `stop_on_failure` decides whether to continue or stop after a failure, according to whether waypoints depend on each other.
- Verify a route by its final status, its missed list and the final poses.
- Troubleshoot from the bottom up: clock, sensors, transforms and localisation, stack, costmaps, planning, control, goal, route.
- The complete pipeline is: map → localisation → goal or route → planning → control → robot motion.

## 14. Knowledge check

1. What is the difference between sending a single goal and following waypoints?
2. How does the waypoint follower use `NavigateToPose`?
3. What do `current_waypoint` and `missed_waypoints` tell you?
4. When would you set `stop_on_failure` to `true`, and when to `false`?
5. Which layer do you check first when a goal fails, and why?
6. A route with five waypoints ends `SUCCEEDED` with `missed_waypoints: [4]` and `stop_on_failure: false`. What happened?

**Answers.** (1) a single goal is one `NavigateToPose` request that you sequence yourself; waypoint navigation sends a list and the follower sequences it; (2) for each waypoint it sends a `NavigateToPose` goal to the BT navigator and waits for the result; (3) the index of the waypoint being pursued, and the indices of waypoints that could not be reached; (4) `true` when later waypoints depend on earlier ones, `false` when they are independent; (5) the bottom layers first (clock, sensors, transforms and localisation), because every other layer depends on them; (6) the last waypoint (index 4) could not be reached, the follower recorded it and carried on, so the other four were reached.

---

## References

- ROS2 Humble documentation: https://docs.ros.org/en/humble/
- Nav2 documentation: https://docs.nav2.org/
- Nav2 getting started: https://docs.nav2.org/getting_started/index.html
- Nav2 configuration guide: https://docs.nav2.org/configuration/index.html
- Nav2 concepts: https://docs.nav2.org/concepts/index.html
- Nav2 repository: https://github.com/ros-navigation/navigation2
- REP 105 (coordinate frames for mobile platforms): https://www.ros.org/reps/rep-0105.html
- Nav2 waypoint follower: https://docs.nav2.org/configuration/packages/configuring-waypoint-follower.html
- Nav2 simple commander (optional Python interface): https://docs.nav2.org/commander_api/index.html

> The links above were not re-checked by the author while preparing this material. Confirm them before publishing.

