#!/usr/bin/env python3
"""High-level gestures composed from the joint database."""

from __future__ import annotations

from typing import Optional

import rospy
from std_msgs.msg import String
from trajectory_msgs.msg import JointTrajectoryPoint

from .AbelMove import AbelMove
from .gesture_library import DEFAULT_DATABASE, GestureDatabase, GestureDefinition


class AbelGesture:
    """Expose a simple API to trigger named gestures."""

    def __init__(self, mover: Optional[AbelMove] = None, database: GestureDatabase = DEFAULT_DATABASE) -> None:
        self.abel = mover or AbelMove()
        self.database = database

        self.gesture_topic_name = "/abel_move/arms/gesture"
        self.gesture_pub = rospy.Publisher(self.gesture_topic_name, String, queue_size=10)

    # ------------------------------------------------------------------
    # Utilities
    def gesture_arms_list(self) -> list[str]:
        """Return the list of available gesture names and log them."""

        names = [gesture.name for gesture in self.database.iter_positions()]
        rospy.loginfo("Available gestures: %s", ", ".join(names))
        return names

    def _build_point(self, definition: GestureDefinition, duration: float) -> JointTrajectoryPoint:
        if definition.positions is None:
            raise ValueError(f"Gesture '{definition.name}' does not define joint positions.")

        point = JointTrajectoryPoint()
        point.positions = list(definition.positions)
        if definition.velocities is not None:
            point.velocities = list(definition.velocities)
        if definition.accelerations is not None:
            point.accelerations = list(definition.accelerations)
        point.time_from_start = rospy.Duration(duration)
        return point

    def perform_gesture(self, name: str, duration: float) -> None:
        """Publish the joint targets associated with *name*."""

        definition = self.database.get(name)
        point = self._build_point(definition, duration)
        self.abel.move_all_joints(point)
        self.gesture_pub.publish(name)

    # ------------------------------------------------------------------
    # Individual gestures
    def neutral_pose(self, duration: float) -> None:
        self.perform_gesture("neutral", duration)

    def neutral_high(self, duration: float) -> None:
        self.perform_gesture("neutral_high", duration)

    def zero_pose(self, duration: float) -> None:
        self.perform_gesture("zero", duration)

    def mano_pose(self, duration: float) -> None:
        self.perform_gesture("handshake", duration)

    def hug_pose(self, duration: float) -> None:
        self.perform_gesture("hug", duration)

    def hello_pose(self, duration: float) -> None:
        self.perform_gesture("hello", duration)

    def test_14(self, duration: float) -> None:
        self.perform_gesture("zero", duration)

    # ------------------------------------------------------------------
    # Sequences
    def movement_sequence_test(self, duration: float) -> None:
        """Perform the named sequence stored in the gesture database."""

        definition = self.database.get("movement_test")
        if not definition.sequence:
            raise ValueError("The 'movement_test' gesture does not define a sequence.")

        for gesture_name in definition.sequence:
            self.perform_gesture(gesture_name, duration)
            rospy.sleep(duration)


if __name__ == "__main__":  # pragma: no cover - debug helper
    rospy.init_node("AbelGesture", log_level=rospy.DEBUG)
    gesture = AbelGesture()
    rospy.loginfo("Available gestures: %s", ", ".join(gesture.gesture_arms_list()))
