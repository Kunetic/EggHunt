"""Tests for the basket on the robot's base: where it is, what lies in it, and that the arm clears it."""

import itertools
import math

import mujoco
import pytest

from egghunt.prefabs.robot_basket import (
    BODY_NAME,
    DROP_SPOTS,
    INNER_LENGTH,
    THICKNESS,
    WALL_HEIGHT,
    attach_robot_basket,
    is_inside_robot_basket,
    to_world,
)
from egghunt.robot.stretch_geometry import WRIST_OVER_BASKET, WRIST_STOWED, WRIST_TILTED_STOWED
from egghunt.robot.stretch_model import find_stretch_xml

FLOOR = (1.0, 2.0, 0.16)
CLEARANCE = 0.002  # Meters the arm and hand must stay away from the basket.
ARM_JOINTS = ("joint_arm_l0", "joint_arm_l1", "joint_arm_l2", "joint_arm_l3")


def test_points_inside_and_outside_the_basket() -> None:
    assert is_inside_robot_basket((1.0, 2.0, 0.19), FLOOR, 0.0)
    assert not is_inside_robot_basket((1.0, 2.0, 0.16 + THICKNESS + WALL_HEIGHT + 0.01), FLOOR, 0.0)
    assert not is_inside_robot_basket((1.0, 2.0, 0.15), FLOOR, 0.0)
    assert not is_inside_robot_basket((1.0 + INNER_LENGTH / 2 + 0.01, 2.0, 0.19), FLOOR, 0.0)


def test_basket_turns_with_the_robot() -> None:
    # Just past the basket's front wall when the robot faces +x; within it, across the basket, when it faces +y.
    point = (1.0 + INNER_LENGTH / 2 + 0.01, 2.0, 0.19)

    assert not is_inside_robot_basket(point, FLOOR, 0.0)
    assert is_inside_robot_basket(point, FLOOR, math.pi / 2)


@pytest.mark.parametrize("yaw", [0.0, 1.0, -2.5])
def test_drop_spots_lie_in_the_basket(yaw: float) -> None:
    for spot in DROP_SPOTS:
        x, y, z = to_world(spot, FLOOR, yaw)
        assert is_inside_robot_basket((x, y, z + 0.025), FLOOR, yaw)


def test_arm_and_hand_clear_the_basket() -> None:
    spec = mujoco.MjSpec.from_file(str(find_stretch_xml()))
    attach_robot_basket(spec)
    model = spec.compile()
    data = mujoco.MjData(model)

    # Let MuJoCo find what touches the basket, counting anything within a margin as touching. The lift's carriage
    # never does: like the basket, its parent is fixed to the base, so MuJoCo leaves the pair out.
    basket = model.body(BODY_NAME).id
    model.geom_margin[model.geom_bodyid == basket] = CLEARANCE

    # Wrist straight anywhere; folded back or over the basket only from the heights the hunt uses them at.
    straight = {"wrist_yaw": 0.0, "wrist_pitch": 0.0, "wrist_roll": 0.0}
    cases = [(lift, straight) for lift in (0.0, 0.1, 0.5)]
    cases += [(lift, wrist) for lift in (0.3, 0.6) for wrist in (WRIST_STOWED, WRIST_TILTED_STOWED, WRIST_OVER_BASKET)]

    for (lift, wrist), arm in itertools.product(cases, (0.0, 0.1, 0.3)):
        mujoco.mj_resetData(model, data)
        data.joint("joint_lift").qpos[0] = lift
        for joint in ARM_JOINTS:
            data.joint(joint).qpos[0] = arm / len(ARM_JOINTS)
        for name, value in wrist.items():
            data.joint(f"joint_{name}").qpos[0] = value
        mujoco.mj_forward(model, data)

        touching = [
            model.body(model.geom_bodyid[geom]).name
            for contact in data.contact[: data.ncon]
            for geom in (contact.geom1, contact.geom2)
            if basket in (model.geom_bodyid[contact.geom1], model.geom_bodyid[contact.geom2])
            and model.geom_bodyid[geom] != basket
        ]
        assert not touching, f"lift {lift}, arm {arm}, wrist {wrist}: {touching}"
