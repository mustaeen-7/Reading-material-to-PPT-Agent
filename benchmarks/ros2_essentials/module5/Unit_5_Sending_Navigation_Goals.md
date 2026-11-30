# Sending Navigation Goals and Verifying Autonomous Motion

## Learning objectives

After working through this reading you will be able to:

- describe what a **navigation goal** contains, including its position and orientation in a coordinate frame;
- send a goal through **RViz2** and send a `NavigateToPose` goal from the **command line**;
- read the action **feedback** and the **final result**;
- verify that the robot is **localised** before sending a goal;
- observe the planned path, the controller behaviour and the robot's movement;
- recognise goal **success, failure, cancellation and timeout** symptoms;
- send **several goals in sequence**;
- explain why valid goal positions, obstacle clearance and the correct map frame matter;
- navigate the simulated robot between locations on the saved map, and troubleshoot goals that do not start, do not reach their target or are reported invalid.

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

- Nav2 is running and ready (Unit 2); you have looked at the costmaps (Unit 3) and the planner and controller (Unit 4).
- The simulation was started from the **default spawn** and the saved map was built from the same spawn, so the robot starts at the **map origin, facing +x**, and a Gazebo world position `(x, y)` is at `(x + 3.0, y − 0.5)` in the map.
- No other node publishes `/cmd_vel` (no teleoperation program).
- Python 3 for the small helper script and the optional sequence script (the ROS script needs the Nav2 Python message packages from the Nav2 installation).

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, goal positions and file names are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

---

## 1. Introduction and motivation

So far you have inspected the parts of Nav2. This unit uses them: you give the robot a destination and watch it drive there by itself. Sending a goal is easy; **knowing whether it was a good goal, and why it succeeded or failed**, is the real skill. That needs three things: a goal expressed correctly (right frame, right orientation), a robot that is really localised, and the habit of watching the feedback, the path and the robot together.

## 2. What a navigation goal contains

The goal of the `NavigateToPose` action is a `geometry_msgs/msg/PoseStamped` (plus an optional behaviour-tree file name that you normally leave empty):

```text
pose:
  header:
    frame_id: map          <- the frame the pose is expressed in
    stamp: ...             <- a time stamp (can be left at zero in command-line examples)
  pose:
    position:    {x: 4.5, y: 0.95, z: 0.0}          <- where, in metres
    orientation: {x: 0.0, y: 0.0, z: 0.0, w: 1.0}   <- which way the robot should face, as a quaternion
```

- **Frame.** The pose means nothing without its frame. Nav2 goals are given in the **`map`** frame (the frame of the saved map). A goal in another frame is transformed to the map frame if the transform exists; if it does not, the goal fails.
- **Position.** `x`, `y` in metres; `z` is 0 for a robot on a flat floor.
- **Orientation.** The heading the robot should have when it arrives, as a **quaternion** `(x, y, z, w)`. On a flat floor only a rotation about z (a yaw) matters, so `x = y = 0`, `z = sin(yaw/2)` and `w = cos(yaw/2)`. The quaternion must have **unit length**; `(0, 0, 0, 0)` is invalid.

### Yaw to quaternion

| Heading (yaw) | Meaning in the map | Quaternion `(x, y, z, w)` |
|---|---|---|
| 0 | facing +x (east in the lab) | (0, 0, 0, 1) |
| π/2 | facing +y (north) | (0, 0, 0.7071, 0.7071) |
| −π/2 | facing −y (south) | (0, 0, −0.7071, 0.7071) |
| π | facing −x (west) | (0, 0, 1, 0) |

These values come from the formula; the helper script below prints them (section 9).

### Tolerances: when is the goal reached?

The controller's **goal checker** decides that the goal is reached when the robot is within `xy_goal_tolerance` of the position **and** within `yaw_goal_tolerance` of the heading. The typical defaults are 0.25 m and 0.25 rad (14°). A goal whose position is reached but whose heading is off by more than the tolerance makes the robot rotate on the spot until it fits. Smaller tolerances are harder to satisfy; very small ones can make a goal difficult to complete.

## 3. Places in the Module 3 lab

Goals are easiest to choose from known places. The table gives some, in the Gazebo world and in the **map** frame (for the default spawn):

| Place | World `(x, y)` | **Map `(x, y)`** | Suggested heading |
|---|---|---|---|
| `start` (the spawn pose) | (−3.00, 0.50) | **(0.00, 0.00)** | 0 (east) |
| `east_of_doorway` | (1.50, 1.45) | **(4.50, 0.95)** | 0 (east) |
| `east_room_south` | (3.00, −0.50) | **(6.00, −1.00)** | −π/2 (south) |
| `west_room_north` | (−2.00, 2.40) | **(1.00, 1.90)** | π (west) |

The conversion is `map = world + (3.0, −0.5)`; the script in section 9 prints these values. They are **computed from the Module 3 layout**; check them in RViz2 by hovering over the map or by using the *Publish Point* tool.

**Goals to avoid, and why** (each is a test in the activity):

| Goal | Map `(x, y)` | Problem |
|---|---|---|
| inside the dividing wall | (3.00, −0.50) | in an obstacle (world (0.0, 0.0) is inside the 0.1 m thick divider) |
| beside the west wall | (−0.90, 0.00) | only 0.1 m from the wall, inside the robot's inscribed radius |
| beyond the east wall | (9.00, −0.50) | outside the room, outside the known map |
| in the gap beside `pillar_2` | (6.725, 1.50) | the 0.55 m gap that Module 3 marked as too tight |

## 4. Verify the robot is localised before sending a goal

A goal is planned **from the robot's pose in the map**. If that pose is wrong, the path starts from the wrong place and the robot drives toward walls that are not where it believes. Check:

```bash
# Terminal 4
ros2 lifecycle get /amcl
ros2 run tf2_ros tf2_echo map base_link
ros2 topic echo /amcl_pose --once
ros2 topic echo /ground_truth --once --no-arr
```

| Check | What you want |
|---|---|
| `/amcl` is `active [3]` | yes |
| `tf2_echo map base_link` | a transform exists and is stable |
| RViz2: the **laser scan** against the **map** | the scan lines lie on the map walls |
| RViz2: the particle cloud (if shown) | a tight cluster around the robot |
| `/amcl_pose` against `/ground_truth` (simulation only) | after converting frames (`map = world + (3.0, −0.5)` for the default spawn) the two agree closely; the difference is the localisation error |

**If the scan does not lie on the walls, do not send a goal.** Correct the pose with *2D Pose Estimate* in RViz2 first. At the start, the pose is the map origin facing +x.

## 5. Send a goal through RViz2

1. Click **Nav2 Goal** in the RViz2 toolbar.
2. Click the target position on the map; **keep the mouse button down and drag** in the direction the robot should face at the end; release.
3. Watch the **path** appear and the robot move.

What happens behind the scenes: the tool publishes a `geometry_msgs/msg/PoseStamped` on `/goal_pose` (frame `map`); the BT navigator, which subscribes to it, starts a `navigate_to_pose` action with that pose. The Navigation2 panel in RViz2 (if shown) reports the state and has a **Cancel** button.

## 6. Send a goal from the command line

Confirm the action and its definition first:

```bash
ros2 action list -t
ros2 action info /navigate_to_pose
ros2 interface show nav2_msgs/action/NavigateToPose
```

Then send the goal for `east_of_doorway`, facing east:

```bash
ros2 action send_goal /navigate_to_pose nav2_msgs/action/NavigateToPose "{pose: {header: {frame_id: map}, pose: {position: {x: 4.5, y: 0.95, z: 0.0}, orientation: {x: 0.0, y: 0.0, z: 0.0, w: 1.0}}}}" --feedback
```

- `ros2 action send_goal <action name> <action type> "<goal in YAML>"` sends one goal; `--feedback` also prints the feedback.
- The YAML is the structure from section 2. `behavior_tree` is left out, which means the default behaviour tree.
- The command waits for the action server, prints whether the goal was **accepted**, prints feedback while the robot moves, then prints the final status.

**Example of the output** (illustrative; the values and layout differ):

```text
Waiting for an action server to become available...
Sending goal:
     pose: ...
Goal accepted with ID: ...
Feedback:
    current_pose: ...
    navigation_time: {sec: 6, nanosec: 0}
    estimated_time_remaining: {sec: 9, nanosec: 0}
    number_of_recoveries: 0
    distance_remaining: 3.1
...
Result:
    {}
Goal finished with status: SUCCEEDED
```

### Feedback and result

| Field | Meaning |
|---|---|
| `current_pose` | where Nav2 believes the robot is (in the map frame) |
| `navigation_time` | time since the goal started |
| `estimated_time_remaining` | Nav2's estimate of the remaining time |
| `number_of_recoveries` | how many recovery behaviours have run; a rising number means trouble |
| `distance_remaining` | the distance still to go; it should fall |

In Humble the **result** is an empty message; **success or failure is told by the final status** of the action: `SUCCEEDED`, `ABORTED` or `CANCELED`. (Later Nav2 releases add error codes to the result; do not rely on them here.)

---

## 7. Success, failure, cancellation and timeout

| Outcome | Final status | Typical symptoms |
|---|---|---|
| **success** | `SUCCEEDED` | `distance_remaining` falls to about 0; the robot stops within the tolerances |
| **failure** | `ABORTED` | planning failed (no valid path); the controller could not make progress; too many recoveries; a transform or costmap problem; a goal timeout inside the behaviour tree |
| **cancellation** | `CANCELED` | the client cancelled (the Cancel button in RViz2, or a cancel request) |
| **timeout / stuck** | usually ends as `ABORTED` after recoveries | the robot stands still or oscillates; `number_of_recoveries` grows; `distance_remaining` does not fall; the Nav2 terminal reports failing to make progress |
| **not started** | no feedback at all | the action server is unavailable (the command keeps waiting), or the goal was rejected |

**Cancelling.** Use the **Cancel** button of the Navigation2 panel. From the command line, a standard action cancel request can be sent to the action's cancel service (a call with an empty goal cancels all goals of that action):

```bash
ros2 service call /navigate_to_pose/_action/cancel_goal action_msgs/srv/CancelGoal "{}"
```

(The service name follows the usual `<action>/_action/cancel_goal` pattern; confirm with `ros2 service list -t | grep cancel`.) After a cancel the robot stops; Nav2 stops commanding it.

## 8. Valid goals and why they matter

A goal is *valid* when the planner can plan a path to it. Check these before sending:

- **Inside the map and in known free space.** Not outside the room, not inside a wall or obstacle.
- **Enough clearance.** The robot's centre must be at least the robot radius (here 0.25 m) from obstacles; closer is forbidden. Prefer 0.55 m or more (outside the inflation zone).
- **Reachable.** A connected route of non-forbidden cells from the robot to the goal must exist (a goal in a room behind a closed gap is not reachable).
- **The right frame.** The pose is in the `map` frame, with coordinates measured from the **map's origin**, not the Gazebo world origin.
- **A sensible orientation.** A unit quaternion; the heading is reachable within the space (a goal in a corridor facing the wall means rotating in place).

If you are unsure about a place, look at the global costmap: a goal on a bright (high-cost) cell is likely to fail or be adjusted by the planner's tolerance.

## 9. Sending several goals in sequence

The simplest way is to send one goal at a time and wait for each to finish, either by hand or with a script. A script does it reliably: it sends a goal, waits for the final status, checks that it **succeeded**, and only then sends the next; it stops if a goal does not succeed.

**Helper for the quaternion and the frame conversion.** Save as `goal_math.py` (plain Python, no ROS needed):

```python
"""Small helpers for navigation goals (plain Python, no ROS needed)."""
import math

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


if __name__ == '__main__':
    print('yaw -> quaternion (x, y, z, w):')
    for name, yaw in (('0', 0.0), ('pi/2', math.pi / 2), ('-pi/2', -math.pi / 2), ('pi', math.pi)):
        q = yaw_to_quaternion(yaw)
        print(f'  yaw {name:6} ->', tuple(round(v, 4) for v in q),
              ' back:', round(quaternion_to_yaw(q), 4))
    print('lab places (world -> map):')
    for name, wx, wy in (('start', -3.0, 0.5), ('east of doorway', 1.5, 1.45),
                         ('east room, south', 3.0, -0.5), ('west room, north', -2.0, 2.4)):
        mx, my = world_to_map(wx, wy)
        print(f'  {name:18} world ({wx:5.2f}, {wy:5.2f}) -> map ({mx:5.2f}, {my:5.2f})')
    print('inflation cost (inscribed 0.25 m, inflation radius 0.55 m, scaling 3.0):')
    for d in (0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60):
        print(f'  {d:4.2f} m from the obstacle -> {inflation_cost(d)}')
    print('centre of a gap, cost from either wall:')
    for name, width in (('doorway 0.90 m', 0.90), ('corridor 0.95 m', 0.95), ('pillar gap 0.55 m', 0.55)):
        d = width / 2
        print(f'  {name:18} centre {d:5.3f} m from each wall -> {inflation_cost(d)}')
```

```bash
python3 goal_math.py
```

The first part of its output was produced by running exactly this file on a computer (plain Python, no ROS2):

```text
yaw -> quaternion (x, y, z, w):
  yaw 0      -> (0.0, 0.0, 0.0, 1.0)  back: 0.0
  yaw pi/2   -> (0.0, 0.0, 0.7071, 0.7071)  back: 1.5708
  yaw -pi/2  -> (0.0, 0.0, -0.7071, 0.7071)  back: -1.5708
  yaw pi     -> (0.0, 0.0, 1.0, 0.0)  back: 3.1416
lab places (world -> map):
  start              world (-3.00,  0.50) -> map ( 0.00,  0.00)
  east of doorway    world ( 1.50,  1.45) -> map ( 4.50,  0.95)
  east room, south   world ( 3.00, -0.50) -> map ( 6.00, -1.00)
  west room, north   world (-2.00,  2.40) -> map ( 1.00,  1.90)
```

**Sequence script.** Save as `send_goals.py` in the same folder. It sends the three goals `east_of_doorway`, `east_room_south` and `start` in turn (map frame):

```python
import rclpy
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.node import Node

from goal_math import yaw_to_quaternion

# (name, x, y, yaw) in the map frame, in metres and radians
GOALS = [
    ('east_of_doorway', 4.5, 0.95, 0.0),
    ('east_room_south', 6.0, -1.0, -1.5708),
    ('start', 0.0, 0.0, 0.0),
]


class GoalSender(Node):

    def __init__(self):
        super().__init__('goal_sender')
        self.client = ActionClient(self, NavigateToPose, 'navigate_to_pose')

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
        remaining = feedback_msg.feedback.distance_remaining
        self.get_logger().info(f'  distance remaining: {remaining:.2f} m')

    def send(self, name, x, y, yaw):
        goal = NavigateToPose.Goal()
        goal.pose = self.make_pose(x, y, yaw)
        self.get_logger().info(f'Sending goal "{name}": x={x} y={y} yaw={yaw}')
        send_future = self.client.send_goal_async(goal, feedback_callback=self.on_feedback)
        rclpy.spin_until_future_complete(self, send_future)
        handle = send_future.result()
        if not handle.accepted:
            self.get_logger().error(f'Goal "{name}" was rejected')
            return False
        result_future = handle.get_result_async()
        rclpy.spin_until_future_complete(self, result_future)
        status = result_future.result().status
        ok = status == GoalStatus.STATUS_SUCCEEDED
        self.get_logger().info(f'Goal "{name}" finished with status {status} ({"SUCCEEDED" if ok else "not succeeded"})')
        return ok


def main(args=None):
    rclpy.init(args=args)
    node = GoalSender()
    node.get_logger().info('Waiting for the navigate_to_pose action server ...')
    node.client.wait_for_server()
    for name, x, y, yaw in GOALS:
        if not node.send(name, x, y, yaw):
            node.get_logger().warn('Stopping: a goal did not succeed.')
            break
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
```

```bash
# Terminal 4, in the folder of the two files
python3 send_goals.py --ros-args -p use_sim_time:=true
```

What it does: it creates an action client for `navigate_to_pose`, waits for the server, builds each `PoseStamped` with the quaternion from the yaw, sends the goal asynchronously, prints the distance remaining from the feedback, waits for the result and checks the status. (The syntax of both files was checked and the helper was run; the sequence script was **not run** with ROS2 or Nav2.) The Nav2 package `nav2_simple_commander` offers a ready-made Python interface (`BasicNavigator`) for the same job; it is an optional alternative.

## 9A. Code: named goals with a packaged goal runner

The standalone `send_goals.py` of section 9 had its goals written inside the file. The package version reads **named places** from `config/lab_places.yaml` (introduced with `plan_only` in Unit 4) or takes coordinates on the command line, and prints a **summary** at the end.

### `amr_sim/go_to.py`

It uses `goal_math.py` from the SLAM module (quaternions, the places file loader):

```python
import math
import sys

import rclpy
from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.utilities import remove_ros_args

from amr_sim.goal_math import load_places, yaw_to_quaternion

USAGE = """usage: ros2 run amr_sim go_to NAME [NAME ...]        named places from config/lab_places.yaml
       ros2 run amr_sim go_to X Y YAW [X Y YAW ...]     map-frame coordinates (metres, radians)
add  --ros-args -p use_sim_time:=true  (and -p places_file:=<path>) as needed"""


def parse_targets(words, places):
    """Turn command-line words into a list of (label, x, y, yaw)."""
    if not words:
        raise ValueError('no goal given')
    try:
        numbers = [float(w) for w in words]
    except ValueError:
        numbers = None
    if numbers is not None:
        if len(numbers) % 3:
            raise ValueError('coordinates come in groups of three: X Y YAW')
        return [(f'({x}, {y})', x, y, yaw) for x, y, yaw in zip(numbers[0::3], numbers[1::3], numbers[2::3])]
    targets = []
    for name in words:
        if name not in places:
            raise ValueError(f'unknown place "{name}"; known places: {", ".join(places)}')
        x, y, yaw = places[name]
        targets.append((name, x, y, yaw))
    return targets


class GoTo(Node):

    def __init__(self):
        super().__init__('go_to')
        share = get_package_share_directory('amr_sim')
        self.declare_parameter('places_file', share + '/config/lab_places.yaml')
        self.client = ActionClient(self, NavigateToPose, 'navigate_to_pose')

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
        fb = feedback_msg.feedback
        self.get_logger().info(
            f'  distance remaining {fb.distance_remaining:.2f} m, recoveries {fb.number_of_recoveries}')

    def send(self, label, x, y, yaw):
        goal = NavigateToPose.Goal()
        goal.pose = self.make_pose(x, y, yaw)
        self.get_logger().info(f'Goal "{label}": x={x} y={y} yaw={yaw:.3f}')
        started = self.get_clock().now()
        send_future = self.client.send_goal_async(goal, feedback_callback=self.on_feedback)
        rclpy.spin_until_future_complete(self, send_future)
        handle = send_future.result()
        if not handle.accepted:
            self.get_logger().error(f'Goal "{label}" was rejected')
            return 'REJECTED', 0.0
        result_future = handle.get_result_async()
        rclpy.spin_until_future_complete(self, result_future)
        status = result_future.result().status
        seconds = (self.get_clock().now() - started).nanoseconds / 1e9
        name = {GoalStatus.STATUS_SUCCEEDED: 'SUCCEEDED', GoalStatus.STATUS_ABORTED: 'ABORTED',
                GoalStatus.STATUS_CANCELED: 'CANCELED'}.get(status, str(status))
        return name, seconds


def main(args=None):
    rclpy.init(args=args)
    node = GoTo()
    words = remove_ros_args(sys.argv)[1:]
    try:
        places, _route = load_places(node.get_parameter('places_file').value)
        targets = parse_targets(words, places)
    except ValueError as error:
        print(f'error: {error}\n{USAGE}')
        node.destroy_node()
        rclpy.shutdown()
        sys.exit(2)
    node.get_logger().info('Waiting for the navigate_to_pose action server ...')
    node.client.wait_for_server()
    summary = []
    for label, x, y, yaw in targets:
        status, seconds = node.send(label, x, y, yaw)
        summary.append((label, status, seconds))
        if status != 'SUCCEEDED':
            node.get_logger().warn('Stopping: the goal did not succeed.')
            break
    print('\nSummary')
    for label, status, seconds in summary:
        print(f'  {label:20} {status:10} {seconds:6.1f} s')
    ok = len(summary) == len(targets) and all(s == 'SUCCEEDED' for _l, s, _t in summary)
    node.destroy_node()
    rclpy.shutdown()
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
```

Add to the `entry_points` of `setup.py`:

```python
            'go_to = amr_sim.go_to:main',
```

```bash
# Terminal 4 (rebuild first: colcon build --packages-select amr_sim; source install/setup.bash)
ros2 run amr_sim go_to east_of_doorway --ros-args -p use_sim_time:=true
ros2 run amr_sim go_to east_of_doorway east_room_south start --ros-args -p use_sim_time:=true      # a sequence
ros2 run amr_sim go_to 6.0 -1.0 -1.5708 --ros-args -p use_sim_time:=true                           # coordinates: X Y YAW
```

What it does: `parse_targets` turns the words on the command line into goals: either names from the places file or groups of three numbers (x, y, yaw in the map frame). For each goal it builds the `PoseStamped` (the quaternion from the yaw), sends it to `navigate_to_pose`, prints the distance remaining and the number of recoveries from the feedback, waits for the final status and measures the time. It **stops at the first goal that does not succeed**, prints a summary table and exits with code 0 (all succeeded) or 1, so a script can react. An unknown name or a wrong number of numbers prints the usage and exits with code 2.

**Format of the summary** (illustrative; invented numbers):

```text
Summary
  east_of_doorway      SUCCEEDED      24.3 s
  east_room_south      SUCCEEDED      19.8 s
  start                SUCCEEDED      41.6 s
```

Use it for Part A of the activity (section 10), and for Part B: `go_to 3.0 -0.5 0.0` sends the goal inside the dividing wall, and `go_to 6.725 1.5 0.0` the one in the gap beside `pillar_2`; read the summary and the Nav2 terminal and compare with your predictions. Check the localisation first (section 4): if needed, `ros2 run amr_sim initial_pose --ros-args -p use_sim_time:=true`.

> **Code status.** The Python files were syntax-checked, and their logic (argument parsing, file loading, calculations) was tested on a computer with the ROS2 libraries replaced by stand-ins. They were **not run with ROS2, Gazebo or Nav2**: expect to debug on the first real run.

---

## 10. Step-by-step practical activity: navigate between locations on the saved map

**Purpose.** Navigate the `scout` between at least two places on the saved map and verify each result; then see what happens with invalid goals.

**Prerequisites.** Nav2 running and ready; robot localised at the start; no other commander.

### Part A: check, then go

1. **Terminal 4:** verify the localisation (section 4). Write down the `/amcl_pose` and `/ground_truth` values and compare them after the frame conversion.
2. **Prediction:** for the goal `east_of_doorway` (4.5, 0.95), where will the path pass, and how long will the drive take at about 0.2 m/s? (The straight-line distance is about 4.6 m, so a little over 20 s.)
3. In RViz2 send the goal **`east_of_doorway`** with the Nav2 Goal tool, facing east. Watch the path, the robot and `ros2 topic echo /cmd_vel`.
4. **Terminal 4:** send the goal **`east_room_south`** from the command line (section 6 with `x: 6.0`, `y: -1.0` and the quaternion for −π/2: `z: -0.7071`, `w: 0.7071`), with `--feedback`. Record the final status, the time and the number of recoveries.
5. Run `send_goals.py` (section 9) to go through `east_of_doorway`, `east_room_south` and back to `start`.
6. After each goal, compare the final pose with the goal: `/amcl_pose` against the goal, and `/ground_truth` (converted) against `/amcl_pose`.

### Part B: invalid and difficult goals

For each goal in the "goals to avoid" table in section 3:

1. **Predict** the outcome (accepted? aborted? adjusted by the tolerance?) and why, using the costmap.
2. Send it (RViz2 or `send_goal`) and record what happens: acceptance, feedback, final status, and any message in the Nav2 terminal.
3. Compare with the prediction. In particular, observe what Nav2 does with the gap beside `pillar_2`: the costmap says the cost there is very high (Unit 3), and Module 3 designed the gap to be too tight.

**Expected observations (illustrative).** The valid goals end `SUCCEEDED` with the robot stopping within about 0.25 m and 0.25 rad of the goal. The goal inside the wall, beside the wall and beyond the east wall are expected to be rejected, adjusted by the planner's tolerance or aborted; the gap beside the pillar is expected to be refused or to end `ABORTED`. **These are predictions to test, not results.**

**How to verify success.** Each valid goal ends with `SUCCEEDED`; the final pose agrees with the goal within the tolerances; `/amcl_pose` and `/ground_truth` agree after conversion; you can explain every invalid or failed goal by one of the causes above.

> **No result is claimed here.** The author has not run Nav2 or the simulation.

---

## 11. Troubleshooting

| Symptom | Likely cause | Remedy |
|---|---|---|
| `send_goal` keeps printing *Waiting for an action server to become available* | the navigation stack is not up, or the action name differs | `ros2 action list -t`; `ros2 lifecycle get /bt_navigator`; start Nav2 (Unit 2) |
| the goal is accepted but the robot does not move | `/cmd_vel` has no subscriber, or another publisher overrides Nav2; the controller is not active | `ros2 topic info /cmd_vel -v`; stop other commanders; `ros2 lifecycle get /controller_server` |
| the goal ends `ABORTED` at once | no valid path (goal in an obstacle or off the map); bad start pose | change the goal; check the costmap and localisation |
| the robot drives away from the goal, or into walls | the pose is wrong: a localisation error or a wrong initial pose | compare scan and map; set the pose again |
| the robot oscillates near the goal | tolerances too tight, or the heading is hard to reach in a narrow place | relax the tolerances; choose a goal with space |
| the robot stops short of the goal | the goal tolerance (0.25 m) is reached | expected; tighten the tolerance only if needed |
| warnings about transforming the goal pose | the goal's frame is wrong or the transform is missing | use `frame_id: map`; check `tf2_echo map base_link` |
| invalid or zero quaternion warnings | an orientation of `(0, 0, 0, 0)` | use a unit quaternion: `(0, 0, 0, 1)` for east |
| the goal is "reached" but the robot is not where the map says | the localisation is off, not the navigation | check the pose; the map and scan in RViz2 |
| the sequence script stops after one goal | a goal did not succeed (the script stops by design) | read its warning; fix the failing goal |

## 12. Common mistakes

- Giving the goal in Gazebo **world** coordinates instead of **map** coordinates.
- Forgetting that the quaternion must be a unit quaternion (and that `w = 1` means "facing +x").
- Sending goals before the robot is localised.
- Choosing goals close to walls and then blaming the controller.
- Judging success by eye instead of by the action's final status and the pose comparison.
- Sending the next goal before the previous one has finished.

## 13. Recap

- A navigation goal is a `PoseStamped` in the `map` frame: a position and a unit-quaternion orientation; yaw `θ` gives `z = sin(θ/2)`, `w = cos(θ/2)`.
- Check the localisation first: scan on the walls, a stable `map → base_link`, `/amcl_pose` consistent with `/ground_truth`.
- Send goals with RViz2's Nav2 Goal tool or with `ros2 action send_goal /navigate_to_pose nav2_msgs/action/NavigateToPose "..." --feedback`.
- Feedback gives the distance remaining and the number of recoveries; the final status is `SUCCEEDED`, `ABORTED` or `CANCELED`.
- A good goal is in known free space, reachable, at least the robot radius (preferably more) from obstacles and in the map frame.
- A script can send several goals one after another, checking the status of each.

## 14. Knowledge check

1. What does a `NavigateToPose` goal contain?
2. Which quaternion makes the robot face west?
3. Why must you check the localisation before sending a goal?
4. What do `distance_remaining` and `number_of_recoveries` tell you?
5. Name three reasons why a goal might be aborted.
6. A robot at world `(1.5, 1.45)` is to be sent to the same place as a goal: what are the map coordinates, for the default spawn?

**Answers.** (1) a pose (frame, position, orientation as a quaternion) and an optional behaviour tree name; (2) `(0, 0, 1, 0)` (a yaw of π); (3) the path is planned from the robot's pose in the map, so a wrong pose gives a wrong path and unsafe motion; (4) how far the robot still has to go (it should fall) and how many recovery behaviours have run (a rising number means trouble); (5) for example no valid path (the goal is in or near an obstacle or off the map), the controller could not make progress, too many recoveries; (6) `(1.5 + 3.0, 1.45 − 0.5) = (4.5, 0.95)`.

---

## References

- ROS2 Humble documentation: https://docs.ros.org/en/humble/
- Nav2 documentation: https://docs.nav2.org/
- Nav2 getting started: https://docs.nav2.org/getting_started/index.html
- Nav2 configuration guide: https://docs.nav2.org/configuration/index.html
- Nav2 concepts: https://docs.nav2.org/concepts/index.html
- Nav2 repository: https://github.com/ros-navigation/navigation2
- REP 105 (coordinate frames for mobile platforms): https://www.ros.org/reps/rep-0105.html
- Nav2 navigate to pose (action and BT): https://docs.nav2.org/configuration/packages/bt-plugins/actions/NavigateToPose.html
- Nav2 simple commander (optional Python interface): https://docs.nav2.org/commander_api/index.html
- ROS2 actions (concepts): https://docs.ros.org/en/humble/Concepts/Basic/About-Actions.html

> The links above were not re-checked by the author while preparing this material. Confirm them before publishing.

