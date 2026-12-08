"""Turns rotations around the vertical axis into the quaternions MuJoCo uses."""

import math


def yaw_to_quat(yaw: float) -> list[float]:
    """Return the rotation quaternion for turning around the vertical axis.

    Yaw is in radians.
    """

    return [math.cos(yaw / 2), 0.0, 0.0, math.sin(yaw / 2)]
