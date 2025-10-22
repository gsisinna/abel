#!/usr/bin/env python3
"""High level helpers around the Dynamixel command interface."""

from __future__ import annotations

from typing import List, Optional, Sequence

import numpy as np
import rospy
from dynamixel_workbench_msgs.msg import DynamixelStateList
from dynamixel_workbench_msgs.srv import DynamixelCommand, DynamixelCommandRequest
from sensor_msgs.msg import JointState
from std_msgs.msg import Header
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint


class AbelMove:
    """Encapsulates the basic motion primitives for the Abel robot."""

    JOINT_NAMES: Sequence[str] = (
        "neck_1",
        "neck_2",
        "neck_3",
        "neck_4",
        "neck_5",
        "shoulder_l1",
        "shoulder_l2",
        "biceps_l",
        "elbow_l",
        "forearm_l",
        "shoulder_r1",
        "shoulder_r2",
        "biceps_r",
        "elbow_r",
        "forearm_r",
    )
    ARM_MOTOR_IDS: Sequence[int] = tuple(range(6, 16))
    NECK_MOTOR_IDS: Sequence[int] = tuple(range(1, 6))

    def __init__(self) -> None:
        self._joint_states_topic = "/dynamixel_workbench/joint_states"
        self._dynamixel_state_topic = "/dynamixel_workbench/dynamixel_state"

        self._joint_states_msg: Optional[JointState] = None
        self._dynamixel_state_msg: Optional[DynamixelStateList] = None

        rospy.Subscriber(self._joint_states_topic, JointState, self.joint_states_callback)
        rospy.Subscriber(self._dynamixel_state_topic, DynamixelStateList, self.get_motor)

        self.goal_dynamixel_position_publisher = rospy.Publisher(
            "/dynamixel_workbench/joint_trajectory", JointTrajectory, queue_size=100
        )

        joint_command_service_name = "/dynamixel_workbench/dynamixel_command"
        rospy.wait_for_service(joint_command_service_name)
        self.joint_command_service = rospy.ServiceProxy(joint_command_service_name, DynamixelCommand)

    # ------------------------------------------------------------------
    # ROS callbacks
    def joint_states_callback(self, msg: JointState) -> None:
        """Store the latest joint state message."""

        self._joint_states_msg = msg

    def get_motor(self, msg: DynamixelStateList) -> DynamixelStateList:
        """Store the latest motor state list and return it for inspection."""

        self._dynamixel_state_msg = msg
        return msg

    # ------------------------------------------------------------------
    # Query helpers
    @property
    def joint_states_msg(self) -> JointState:
        """Return the most recent joint state message.

        Raises
        ------
        RuntimeError
            If no message has been received yet.
        """

        if self._joint_states_msg is None:
            raise RuntimeError("Joint state information is not available yet.")
        return self._joint_states_msg

    def get_joint_names(self) -> Sequence[str]:
        """Return the joint names published by the hardware."""

        return tuple(self.joint_states_msg.name)

    # ------------------------------------------------------------------
    # Motion primitives
    def min_jerk(self, setpoint: Sequence[float], frequency: float, move_time: float) -> None:
        """Generate and publish a minimum-jerk trajectory."""

        current = np.array(self.joint_states_msg.position, dtype=float)
        target = np.array(setpoint, dtype=float)
        timefreq = max(int(move_time * frequency), 1)

        trajectory: List[np.ndarray] = []
        trajectory_derivative: List[np.ndarray] = []

        rospy.logdebug("Generating minimum-jerk trajectory")

        for time_index in range(1, timefreq):
            scale = time_index / timefreq
            coeff = (
                10.0 * scale**3
                - 15.0 * scale**4
                + 6.0 * scale**5
            )
            derivative_coeff = (
                30.0 * scale**2
                - 60.0 * scale**3
                + 30.0 * scale**4
            )
            trajectory.append(current + (target - current) * coeff)
            trajectory_derivative.append(
                frequency * (1.0 / timefreq) * (target - current) * derivative_coeff
            )

        msg = JointTrajectory()
        msg.header = Header(stamp=rospy.Time.now())
        msg.joint_names = list(self.JOINT_NAMES)

        rospy.logdebug("Publishing %d trajectory waypoints", len(trajectory))

        for index in range(1, timefreq - 1):
            point = JointTrajectoryPoint()
            point.positions = np.around(trajectory[index], 4).tolist()
            point.velocities = np.around(trajectory_derivative[index], 4).tolist()
            point.time_from_start = rospy.Duration(move_time)
            msg.points.append(point)

        self.goal_dynamixel_position_publisher.publish(msg)
        rospy.loginfo("Minimum-jerk trajectory published with %d points", len(msg.points))

    def move_all_joints(self, point: JointTrajectoryPoint) -> None:
        """Publish a single waypoint for the provided joint configuration."""

        msg = JointTrajectory()
        msg.header = Header(stamp=rospy.Time.now())
        msg.joint_names = list(self.JOINT_NAMES)
        msg.points.append(point)
        self.goal_dynamixel_position_publisher.publish(msg)

    def goal_all_joints(self, positions: Sequence[float]) -> None:
        """Command each joint to the target position using the low level API."""

        for joint_id, position in zip(self.ARM_MOTOR_IDS, positions):
            self.move_one_joint(joint_id, position)

    # ------------------------------------------------------------------
    # Dynamixel helpers
    def move_one_joint(self, joint_id: int, position: float, unit: str = "rad") -> None:
        """Send a goal position command to a single joint."""

        request = DynamixelCommandRequest()
        request.addr_name = "Goal_Position"
        request.id = joint_id
        request.value = position
        result = self.joint_command_service(request)
        rospy.logdebug("Commanded joint %s to %s %s. Result: %s", joint_id, position, unit, result)

    def send_command(self, motor_id: int, addr_name: str, value: int) -> None:
        """Send a raw command through the Dynamixel interface."""

        request = DynamixelCommandRequest()
        request.id = motor_id
        request.addr_name = addr_name
        request.value = value
        result = self.joint_command_service(request)
        rospy.logdebug("Command %s/%s -> %s returned %s", motor_id, addr_name, value, result)

    def set_joints_torque(self, state: int) -> None:
        """Enable or disable torque for all arm joints."""

        value = 1 if state == 1 else 0
        for motor_id in self.ARM_MOTOR_IDS:
            self.send_command(motor_id, "Torque_Enable", value)

    def set_neck_torque(self, state: int) -> None:
        """Enable or disable torque for all neck joints."""

        value = 1 if state == 1 else 0
        for motor_id in self.NECK_MOTOR_IDS:
            self.send_command(motor_id, "Torque_Enable", value)

    # ------------------------------------------------------------------
    # Diagnostic helpers
    def sort_joints(self) -> List[float]:
        """Return the current joint positions ordered according to :data:`JOINT_NAMES`."""

        joints = list(self.joint_states_msg.position)
        ordering = [6, 7, 8, 9, 10, 11, 12, 0, 2, 4, 13, 14, 1, 3, 5]
        return [joints[index] for index in ordering]

    def capture_position_arms(self, lag: float) -> None:
        """Temporarily disable torque to manually capture a new arm pose."""

        rospy.loginfo("Preparing arm pose capture. Torques will be disabled in 3 seconds…")
        rospy.sleep(3)
        self.set_joints_torque(0)
        rospy.loginfo("Create the desired pose and hold it for %.1f seconds", lag)
        rospy.sleep(lag)
        self.set_joints_torque(1)
        pose = self.sort_joints()
        rospy.loginfo("Captured arm joints: %s", pose[5:15])

    def capture_position_neck(self, lag: float) -> None:
        """Temporarily disable torque to manually capture a new neck pose."""

        rospy.loginfo("Preparing neck pose capture. Torques will be disabled in 3 seconds…")
        rospy.sleep(3)
        self.set_neck_torque(0)
        rospy.loginfo("Create the desired neck pose and hold it for %.1f seconds", lag)
        rospy.sleep(lag)
        self.set_neck_torque(1)
        pose = self.sort_joints()
        rospy.loginfo("Captured neck joints: %s", pose[0:5])

    # ------------------------------------------------------------------
    # Parameter tuning helpers
    def _validate_percentage(self, value: float) -> None:
        if not 0 <= value <= 100:
            raise ValueError("Values must be expressed as a percentage in the range [0, 100].")

    def set_current(self, motor_id: int, value: float) -> None:
        """Set the current limit for a single joint expressed as a percentage."""

        self._validate_percentage(value)
        scale = 2047 / 100
        self.send_command(motor_id, "Current_Limit", int(value * scale))

    def set_joints_current(self, value: float) -> None:
        """Set the current limit for all arm joints."""

        self._validate_percentage(value)
        for motor_id in self.ARM_MOTOR_IDS:
            self.set_current(motor_id, value)

    def set_compliance(self, motor_id: int, value: float) -> None:
        """Adjust the proportional gain for a single joint."""

        self._validate_percentage(value)
        scale = 8
        self.send_command(motor_id, "Position_P_Gain", int(value * scale))

    def set_joints_compliance(self, value: float) -> None:
        """Adjust the proportional gain for all arm joints."""

        self._validate_percentage(value)
        for motor_id in self.ARM_MOTOR_IDS:
            self.set_compliance(motor_id, value)

    def set_velocity(self, motor_id: int, value: float) -> None:
        """Set the velocity limit for a single joint."""

        self._validate_percentage(value)
        scale = 0.5
        self.send_command(motor_id, "Profile_Velocity", int(value * scale))

    def set_joints_velocity(self, value: float) -> None:
        """Set the velocity limit for all arm joints."""

        self._validate_percentage(value)
        for motor_id in self.ARM_MOTOR_IDS:
            self.set_velocity(motor_id, value)

    def set_acceleration(self, motor_id: int, value: float) -> None:
        """Set the acceleration limit for a single joint."""

        self._validate_percentage(value)
        scale = 0.5
        self.send_command(motor_id, "Profile_Acceleration", int(value * scale))

    def set_joints_acceleration(self, value: float) -> None:
        """Set the acceleration limit for all arm joints."""

        self._validate_percentage(value)
        for motor_id in self.ARM_MOTOR_IDS:
            self.set_acceleration(motor_id, value)
