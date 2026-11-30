"""ROS 2 Humble CLI checks used by the plan verifier."""
import pytest

from ppt_agent.plan_verifier import check_humble


@pytest.mark.parametrize("cmd", [
    "ros2 topic list -t | grep -i -E 'LaserScan|Odometry'",          # flags after a pipe belong to grep
    "ros2 run nav2_map_server map_saver_cli -f ~/maps/lab/lab_v1",    # program arguments after ros2 run
    "ros2 run amr_sim keyboard_drive --ros-args -r cmd_vel:=cmd_vel_in",
    "ros2 launch slam_toolbox online_async_launch.py --show-args",
    "ros2 lifecycle set /map_server configure",
    "ros2 lifecycle get /map_server",
    "ros2 service list -t | grep map_server",
    "ros2 pkg prefix slam_toolbox",
    "ros2 topic type /map",
    "ros2 topic echo -h",
    "ros2 topic echo --qos-durability transient_local --qos-reliability reliable /map --once --no-arr",
])
def test_documented_humble_commands_pass(cmd):
    assert check_humble(cmd) is None


@pytest.mark.parametrize("cmd", ["ros2 topic echo /scan --bogus", "ros2 frobnicate x", "ros2 topic list --nope | grep x"])
def test_invented_commands_and_flags_are_flagged(cmd):
    assert check_humble(cmd) is not None


def test_action_send_goal_with_feedback_passes():
    assert check_humble('ros2 action send_goal /navigate_to_pose nav2_msgs/action/NavigateToPose "{pose: {}}" --feedback') is None


def test_calculation_checks_apply_only_when_the_reading_states_them():
    from ppt_agent.plan_verifier import KNOWN_CALCULATIONS
    corpus = "facing +y: quaternion (0, 0, 0.7071, 0.7071); doorway centre cost 138"
    names = [c[0] for c in KNOWN_CALCULATIONS if all(lit in corpus for lit in c[3])]
    assert any("yaw pi/2" in n for n in names) and any("doorway" in n for n in names)
    assert not any("drift" in n or "beam" in n for n in names)
    for _name, got, stated, _lits in KNOWN_CALCULATIONS:
        assert got == stated


def test_negative_numbers_inside_quoted_goal_are_not_flags():
    cmd = ('ros2 action send_goal /follow_waypoints nav2_msgs/action/FollowWaypoints '
           '"{poses: [{header: {frame_id: map}, pose: {orientation: {z: -0.7071, w: 0.7071}}}]}" --feedback')
    assert check_humble(cmd) is None
    assert check_humble('ros2 topic list -t | grep -i -E "Twist|cmd_vel"') is None
