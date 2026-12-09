"""Tests for picking the next egg: the nearest to drive to, an egg in a drawer counting as further away."""

import numpy as np

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.choose_egg import ChooseEgg
from egghunt.world.floor_map import FloorMap
from egghunt.world.world_state import DrawerState, ObjectState, RobotState, WorldState

EGGS = {"near": (1.5, 1.0, 0.8), "far": (3.5, 1.0, 0.8), "in_drawer": (1.0, 2.0, 0.3)}
DRAWER = DrawerState(
    id="cabinet/drawer", handle=(1.0, 1.8, 0.4), pull=(0.0, -1.0), opening=0.0, max_opening=0.4,
    front=(1.0, 1.8), top=0.45,
)  # fmt: skip


def stance(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """Park half a meter back from the egg, against the reach direction."""

    x, y, z = world.find(memory.egg_id).position
    return x - memory.approach[0] * 0.5, y - memory.approach[1] * 0.5, z


def world(floor_map: FloorMap | None) -> WorldState:
    robot = RobotState(x=0.5, y=0.5, yaw=0.0, lift=0.0, arm=0.0, gripper=0.0, grasp_point=(0.0, 0.0, 0.0))
    objects = [ObjectState(egg_id, "egg", position) for egg_id, position in EGGS.items()]
    return WorldState(time=0.0, robot=robot, objects=objects, floor_map=floor_map, drawers=(DRAWER,))


def open_floor() -> FloorMap:
    return FloorMap((0.0, 0.0), 0.05, np.zeros((80, 80), dtype=bool))


def memory(eggs: list[str]) -> HuntMemory:
    approaches = {"near": (0.0, 1.0), "far": (0.0, 1.0), "in_drawer": (0.0, 1.0)}
    return HuntMemory(eggs_left=eggs, approaches=approaches, drawers={"in_drawer": DRAWER.id})


def choose(eggs: list[str], floor_map: FloorMap | None) -> str:
    hunt_memory = memory(eggs)
    assert ChooseEgg(stance, stance, stance).update(hunt_memory, world(floor_map)) == "found"
    return hunt_memory.egg_id


def test_nearest_egg_is_fetched_first() -> None:
    assert choose(["far", "near"], open_floor()) == "near"


def test_egg_in_a_drawer_counts_as_further_away() -> None:
    # The drawer's stance is about 1.1 m away, the near egg's 1.0 m, but the drawer adds a meter.
    assert choose(["in_drawer", "near"], open_floor()) == "near"
    assert choose(["in_drawer", "far"], open_floor()) == "in_drawer"


def test_egg_with_no_way_there_comes_last() -> None:
    floor_map = open_floor()
    floor_map.blocked[5:15, 25:35] = True  # Around the near egg's stance, at (1.5, 0.5).

    assert choose(["near", "far"], floor_map) == "far"


def test_without_a_floor_map_eggs_are_fetched_in_order() -> None:
    assert choose(["far", "near"], None) == "far"


def test_chosen_egg_leaves_the_list_and_sets_the_reach() -> None:
    hunt_memory = memory(["far", "near"])
    ChooseEgg(stance, stance, stance).update(hunt_memory, world(open_floor()))

    assert hunt_memory.eggs_left == ["far"]
    assert hunt_memory.approach == (0.0, 1.0)
