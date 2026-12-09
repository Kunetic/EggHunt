"""Tests for stepping aside from an open drawer before setting an egg in the robot's basket."""

import numpy as np
import pytest

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.step_aside import ASIDE_MARGIN, StepAside
from egghunt.robot.states.targets import drop_spot
from egghunt.world.floor_map import FloorMap
from egghunt.world.world_state import DrawerState, RobotState, WorldState

# The robot faces +x at the origin, its arm reaching out to its right, toward a drawer that pulls out along +y.
DRAWER_Y = -0.45


def drawer(top: float, half_width: float = 0.28, middle_x: float = 0.0) -> DrawerState:
    return DrawerState(
        id="counter/drawer", handle=(middle_x, DRAWER_Y + 0.06, top - 0.1), pull=(0.0, 1.0), opening=0.38,
        max_opening=0.54, front=(middle_x, DRAWER_Y), top=top, half_width=half_width,
    )  # fmt: skip


def world(the_drawer: DrawerState, floor_map: FloorMap | None = None) -> WorldState:
    robot = RobotState(x=0.0, y=0.0, yaw=0.0, lift=1.0, arm=0.0, gripper=0.0, grasp_point=(0.0, 0.0, 1.0))
    return WorldState(time=0.0, robot=robot, objects=[], floor_map=floor_map, drawers=(the_drawer,))


def start(the_world: WorldState) -> tuple[StepAside, HuntMemory, str | None]:
    memory = HuntMemory(eggs_left=[], approaches={}, drawer_id="counter/drawer")
    state = StepAside()
    state.enter(memory, the_world)
    return state, memory, state.update(memory, the_world)


def open_floor() -> FloorMap:
    return FloorMap((-3.0, -3.0), 0.05, np.zeros((120, 120), dtype=bool))


def test_a_drawer_below_the_hand_needs_no_step() -> None:
    assert start(world(drawer(top=0.12)))[2] == "not_needed"


def test_a_narrow_drawer_clear_of_the_basket_needs_no_step() -> None:
    assert start(world(drawer(top=0.6, half_width=0.05, middle_x=0.6)))[2] == "not_needed"


def test_robot_rolls_the_shorter_free_way_until_the_basket_is_clear() -> None:
    the_world = world(drawer(top=0.87), open_floor())
    state, memory, outcome = start(the_world)
    spot_x = drop_spot(memory, the_world)[0]

    # The basket is on the back of the base, behind the drawer's middle: rolling back, until the spot over it lies
    # the margin past the drawer's side, is the shorter way.
    assert spot_x < 0
    assert outcome is None
    assert state.goal == pytest.approx(-0.28 - ASIDE_MARGIN - spot_x)
    assert memory.wheels[0] < 0


def test_robot_rolls_the_other_way_when_one_way_is_blocked() -> None:
    floor_map = open_floor()
    floor_map.blocked[:, :55] = True  # Everything behind the robot, from x = -0.25 back.
    state, memory, outcome = start(world(drawer(top=0.87), floor_map))

    assert outcome is None
    assert state.goal > 0
    assert memory.wheels[0] > 0


def test_robot_with_no_way_free_is_blocked() -> None:
    floor_map = open_floor()
    floor_map.blocked[:, :55] = True
    floor_map.blocked[:, 65:] = True  # And everything from x = 0.25 on.

    assert start(world(drawer(top=0.87), floor_map))[2] == "blocked"
