#!/usr/bin/env python3
"""Convenience node that wires together the Abel motion helpers."""

from __future__ import annotations

from typing import Dict

import rospy
from moveit_msgs.msg import DisplayTrajectory
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64, Float64MultiArray, String
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

from abel_move.AbelGesture import AbelGesture
from abel_move.AbelMove import AbelMove
from abel_move.MoveAbelArms import MoveAbelArms
from abel_move.MoveAbelNeck import MoveAbelNeck

abel = AbelMove()
arms = MoveAbelArms()
neck = MoveAbelNeck()
gesture = AbelGesture(abel)

GESTURE_ALIASES: Dict[str, str] = {
    "neutral_pose": "neutral",
    "neutral_high": "neutral_high",
    "zero_pose": "zero",
    "mano_pose": "handshake",
    "hug_pose": "hug",
    "hello_pose": "hello",
}
GESTURE_DURATION_PARAM = "/abel_move/arms/gesture_duration"


def _gesture_duration() -> float:
    return float(rospy.get_param(GESTURE_DURATION_PARAM, 5.0))


def lookat_callback(message: Float64MultiArray) -> None:
    rospy.loginfo("Received neck look-at target: %s", message.data)
    if len(message.data) < 2:
        rospy.logwarn("Look-at command requires two values: x and y.")
        return

    x, y = message.data[:2]
    if abs(x) <= 1 and abs(y) <= 1:
        neck.look_xy(x, y, _gesture_duration())
    else:
        rospy.logwarn("Look-at values must be within [-1, 1]. Received: (%s, %s)", x, y)


def inv_kin_callback(message: Float64MultiArray) -> None:
    rospy.loginfo("Inverse kinematics request: %s", message.data)
    if len(message.data) < 3:
        rospy.logwarn("Inverse kinematics requires x, y and z coordinates.")
        return

    arms.inverse_kinematics(message.data[0], message.data[1], message.data[2])


def gesture_arms_callback(message: String) -> None:
    gesture_name = message.data.strip()
    if not gesture_name:
        rospy.logwarn("Received an empty gesture command.")
        return

    lookup_name = GESTURE_ALIASES.get(gesture_name, gesture_name)
    try:
        gesture.perform_gesture(lookup_name, _gesture_duration())
    except KeyError as exc:
        rospy.logwarn("Unknown gesture '%s': %s", gesture_name, exc)


def gesture_neck_callback(message: String) -> None:
    rospy.loginfo("Received neck gesture command: %s", message.data)
    try:
        getattr(neck, message.data)(_gesture_duration())
    except AttributeError:
        rospy.logwarn("Unknown neck gesture '%s'", message.data)


def capture_arms_callback(message: Float64) -> None:
    rospy.loginfo("Capture arms command: %s", message.data)
    if int(message.data) == 1:
        abel.capture_position_arms(_gesture_duration())
    else:
        rospy.loginfo("Send 1 to start arms gesture acquisition.")


def capture_neck_callback(message: Float64) -> None:
    rospy.loginfo("Capture neck command: %s", message.data)
    if int(message.data) == 1:
        abel.capture_position_neck(_gesture_duration())
    else:
        rospy.loginfo("Send 1 to start neck gesture acquisition.")


def moveit_joint_state_callback(message: JointState) -> None:
    point = JointTrajectoryPoint()
    point.positions = [
        0.003067961661145091,
        -0.39576706290245056,
        0.2929903268814087,
        -0.43411657214164734,
        0.8590292930603027,
        *message.position[:10],
    ]
    point.time_from_start = rospy.Duration(2)
    abel.move_all_joints(point)


def moveit_trajectory_callback(message: JointTrajectory) -> None:
    rospy.loginfo("Publishing planned MoveIt trajectory with %d points", len(message.points))
    abel.goal_dynamixel_position_publisher.publish(message)


def planned_path_callback(message: DisplayTrajectory) -> None:
    if not message.trajectory:
        rospy.logdebug("Planned path callback received an empty trajectory.")
        return

    trajectory = message.trajectory[0].joint_trajectory
    rospy.loginfo(
        "Received planned path with %d points for joints: %s",
        len(trajectory.points),
        ", ".join(trajectory.joint_names),
    )
    abel.goal_dynamixel_position_publisher.publish(trajectory)


if __name__ == "__main__":
    rospy.init_node("main", log_level=rospy.DEBUG)

    rospy.Subscriber("/abel_move/neck/lookat", Float64MultiArray, lookat_callback)
    rospy.Subscriber("/abel_move/arms/inverse_kinematics", Float64MultiArray, inv_kin_callback)

    rospy.Subscriber("/abel_move/arms/gesture", String, gesture_arms_callback)
    rospy.Subscriber("/abel_move/neck/gesture", String, gesture_neck_callback)

    rospy.Subscriber("/abel_move/arms/capture", Float64, capture_arms_callback)
    rospy.Subscriber("/abel_move/neck/capture", Float64, capture_neck_callback)

    rospy.Subscriber("/joint_states", JointState, moveit_joint_state_callback, queue_size=100)
    rospy.Subscriber("/planned_trajectory", JointTrajectory, moveit_trajectory_callback, queue_size=100)
    rospy.Subscriber("move_group/display_planned_path", DisplayTrajectory, planned_path_callback, queue_size=100)

    arms.initialize()
    rospy.sleep(3)

    gesture.neutral_high(_gesture_duration())
    rospy.sleep(3)

    gesture.movement_sequence_test(_gesture_duration())
    neck.neck_sequence_test(_gesture_duration())
    gesture.zero_pose(_gesture_duration())
    rospy.sleep(5)

    rospy.spin()
