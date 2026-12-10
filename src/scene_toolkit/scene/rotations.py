"""Turns rotations around the vertical axis into the quaternions MuJoCo uses."""

import math


def yaw_to_quat(yaw: float) -> list[float]:
    """Return the rotation quaternion for turning around the vertical axis.

    Yaw is in radians.
    """

    return [math.cos(yaw / 2), 0.0, 0.0, math.sin(yaw / 2)]


def yaw_roll_to_quat(yaw: float, roll: float) -> list[float]:
    """Return the rotation quaternion for turning around the vertical axis by yaw, then around the turned x axis
    by roll. Both are in radians.
    """

    cos_yaw, sin_yaw = math.cos(yaw / 2), math.sin(yaw / 2)
    cos_roll, sin_roll = math.cos(roll / 2), math.sin(roll / 2)

    return [cos_yaw * cos_roll, cos_yaw * sin_roll, sin_yaw * sin_roll, sin_yaw * cos_roll]
