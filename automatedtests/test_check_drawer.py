"""Tests for opening a drawer: pulled all the way out, or as far as the arm pulls a deep one, and checked open."""

from dataclasses import replace

import pytest

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.check_drawer import DRAWER_PULL_REACH, EGG_OUT, OPEN_SLACK, CheckDrawer
from egghunt.robot.states.targets import pulled_open
from egghunt.world.world_state import DrawerState, ObjectState, RobotState, WorldState

FACE_Y = 1.8  # The cabinet's face; its drawer pulls out along -y.


def check(max_opening: float, opening: float, egg_out: float) -> str:
    """Check a drawer pulled out some way, with the egg in it lying some way out in front of the face."""

    drawer = DrawerState(
        id="cabinet/drawer", handle=(1.0, FACE_Y - opening - 0.06, 0.4), pull=(0.0, -1.0), opening=opening,
        max_opening=max_opening, front=(1.0, FACE_Y - opening), top=0.45,
    )  # fmt: skip
    robot = RobotState(x=0.5, y=0.5, yaw=0.0, lift=0.0, arm=0.0, gripper=0.0, grasp_point=(0.0, 0.0, 0.0))
    egg = ObjectState("egg1", "egg", (1.0, FACE_Y - egg_out, 0.3))
    world = WorldState(time=0.0, robot=robot, objects=[egg], floor_map=None, drawers=(drawer,))
    memory = HuntMemory(eggs_left=["egg1"], approaches={}, egg_id="egg1", drawer_id=drawer.id)

    return CheckDrawer().update(memory, world)


def test_a_drawer_pulled_nearly_all_the_way_out_is_open() -> None:
    assert check(max_opening=0.3, opening=0.3 - OPEN_SLACK + 0.01, egg_out=0.1) == "open"
    assert check(max_opening=0.3, opening=0.3 - OPEN_SLACK - 0.01, egg_out=0.1) == "shut"


def test_a_deep_drawer_pulled_as_far_as_the_arm_pulls_it_is_open() -> None:
    # A kitchen counter's drawer slides out further than the arm pulls it in one stroke.
    opening = DRAWER_PULL_REACH - OPEN_SLACK + 0.01
    assert check(max_opening=0.54, opening=opening, egg_out=EGG_OUT + 0.01) == "open"
    assert check(max_opening=0.54, opening=opening, egg_out=EGG_OUT - 0.01) == "too_deep"
    assert check(max_opening=0.54, opening=DRAWER_PULL_REACH - OPEN_SLACK - 0.01, egg_out=0.1) == "shut"


def test_pulling_a_drawer_deeper_than_a_stroke_stops_with_the_arm_still_out() -> None:
    drawer = DrawerState(
        id="cabinet/drawer", handle=(1.0, FACE_Y - 0.06, 0.4), pull=(0.0, -1.0), opening=0.0, max_opening=0.54,
        front=(1.0, FACE_Y), top=0.45,
    )  # fmt: skip
    robot = RobotState(x=0.5, y=0.5, yaw=0.0, lift=0.0, arm=0.48, gripper=0.0, grasp_point=(0.0, 0.0, 0.0))
    world = WorldState(time=0.0, robot=robot, objects=[], floor_map=None, drawers=(drawer,))
    memory = HuntMemory(eggs_left=[], approaches={}, drawer_id=drawer.id)
    memory.targets["arm"] = 0.48

    # All the way out would take the arm to 0.48 - 0.52 < 0; it stops at the room it keeps instead.
    assert pulled_open(0.02, room=0.09)(memory, world) == 0.09
    # A drawer that comes all the way out within the stroke is pulled all the way, less the distance short.
    shallow = replace(drawer, max_opening=0.3)
    assert pulled_open(0.02, room=0.09)(memory, replace(world, drawers=(shallow,))) == pytest.approx(0.2)
