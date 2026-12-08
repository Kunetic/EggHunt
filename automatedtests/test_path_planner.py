"""Tests for the floor map and the path planner that drives around obstacles."""

import math
from pathlib import Path

import mujoco
import numpy as np

from egghunt.project_folders import PREFAB_FOLDER
from egghunt.robot.path_planner import plan_path
from egghunt.world.floor_map import FloorMap, build_floor_map
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.scene.scene_builder import build_scene

TEST_ROOM = Path(__file__).parent / "data" / "test_room.json"


def open_map_with_wall() -> FloorMap:
    """A 4 by 4 meter map with a wall across the middle, open only at its right end."""

    blocked = np.zeros((80, 80), dtype=bool)
    blocked[39:41, :60] = True

    return FloorMap((0.0, 0.0), 0.05, blocked)


def test_straight_way_is_one_stretch() -> None:
    path = plan_path(open_map_with_wall(), (0.5, 0.5), (3.5, 0.5))

    assert path == [(3.5, 0.5)]


def test_way_goes_around_the_wall_and_ends_at_the_goal() -> None:
    floor_map = open_map_with_wall()
    path = plan_path(floor_map, (0.5, 0.5), (0.5, 3.5))

    assert path[-1] == (0.5, 3.5)
    assert any(x > 3.0 for x, _ in path)  # It passes the wall's open end.
    for start, end in zip([(0.5, 0.5), *path], path):
        steps = int(math.dist(start, end) / 0.025) + 1
        for step in range(steps + 1):
            point = np.add(start, np.subtract(end, start) * step / steps)
            assert floor_map.is_free(*floor_map.cell_at(*point))


def test_blocked_goal_has_no_way() -> None:
    assert plan_path(open_map_with_wall(), (0.5, 0.5), (1.0, 2.0)) is None


def test_floor_map_blocks_walls_and_table_but_not_the_open_floor() -> None:
    model = build_scene(load_layout(TEST_ROOM), PrefabLibrary([PREFAB_FOLDER])).spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    floor_map = build_floor_map(model, data, robot_radius=0.3)

    def free(x: float, y: float) -> bool:
        return floor_map.is_free(*floor_map.cell_at(x, y))

    assert free(1.0, 1.0)
    assert not free(2.0, 3.5)  # The table.
    assert not free(0.2, 2.0)  # Within the robot's radius of the west wall.
    assert free(0.95, 0.0)  # The 0.9 m doorway leaves a 0.3 m way through.
