"""Tests for the wheel speeds that turn and drive the Stretch's base."""

import math

import pytest

from egghunt.robot.base_driver import (
    MAX_WHEEL_CHANGE,
    MAX_WHEEL_SPEED,
    angle_difference,
    drive_wheels,
    ramp_wheels,
    roll_wheels,
    turn_wheels,
)
from egghunt.world.world_state import RobotState


def robot_at(x: float, y: float, yaw: float) -> RobotState:
    return RobotState(x=x, y=y, yaw=yaw, lift=0.0, arm=0.0, gripper=0.0, grasp_point=(0.0, 0.0, 0.0))


def test_turning_left_spins_the_right_wheel_forward() -> None:
    left, right = turn_wheels(robot_at(0, 0, 0), math.radians(10))

    assert right > 0 and left == -right


def test_angle_difference_takes_the_short_way_round() -> None:
    assert angle_difference(math.radians(170), math.radians(-170)) == pytest.approx(math.radians(-20))


def test_driving_to_a_point_ahead_drives_both_wheels_forward() -> None:
    left, right = drive_wheels(robot_at(0, 0, 0), (1.0, 0.0))

    assert left == right == MAX_WHEEL_SPEED


def test_point_behind_only_turns() -> None:
    left, right = drive_wheels(robot_at(0, 0, 0), (-1.0, 0.1))

    assert left == -right


def test_rolling_slows_down_near_the_goal() -> None:
    assert roll_wheels(-0.01) == pytest.approx((-0.4, -0.4))


def test_wheel_commands_ramp_instead_of_jumping() -> None:
    assert ramp_wheels((0.0, 0.0), (6.0, -6.0)) == (MAX_WHEEL_CHANGE, -MAX_WHEEL_CHANGE)
    assert ramp_wheels((1.0, 1.0), (1.1, 0.9)) == pytest.approx((1.1, 0.9))
