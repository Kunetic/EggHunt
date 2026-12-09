"""Tells which doors of a layout the robot can open, for the apartment generator.

The robot opens a door the way door_crossing.py plans it: it drives up to a spot in front of the door, straight
at it for the last stretch, opens it, and drives through. So a door passes when, from every room beside it,
the robot can reach the run-up, the spot it opens the door from, and the start of the drive through the doorway,
and from the room on the far side, the spot where that drive ends.
"Can reach" means: the spots lie in the same open stretch of floor as the room's spot, on the map the robot plans
on. The check builds the bare apartment (walls and doors) in MuJoCo, and reads its doors as the robot sees them.
"""

from collections import deque
from dataclasses import dataclass

import mujoco
import numpy as np

from egghunt.robot.control_loop import MAP_MARGIN
from egghunt.robot.door_crossing import STANCE_RUN_UP, lever_stance, parking_for_pull, passage
from egghunt.robot.path_planner import NEIGHBORS
from egghunt.robot.stretch_geometry import STOWED_RADIUS
from egghunt.world.floor_map import FloorMap, build_floor_map
from egghunt.world.sim_reader import read_door
from egghunt.world.world_state import DoorState
from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.scene.door_latches import find_door_latches
from scene_toolkit.scene.scene_builder import BuiltScene, build_scene

Point = tuple[float, float]


@dataclass(frozen=True)
class Floor:
    """An apartment built in MuJoCo, as the robot would know it: its floor map, the map's open stretches, and the
    doors."""

    built: BuiltScene
    model: mujoco.MjModel
    data: mujoco.MjData
    floor_map: FloorMap
    regions: np.ndarray
    doors: dict[str, DoorState]


def robot_door_check(layout: Layout, spots: dict[str, list[Point]]) -> set[str]:
    """Return the ids of the doors the robot can open from each of their spots, one spot per room beside a door."""

    floor = read_floor(layout, PrefabCatalog(PrefabLibrary([])))

    return {
        door_id
        for door_id, door in floor.doors.items()
        if door_opens(floor.floor_map, floor.regions, door, spots[door_id])
    }


def read_floor(layout: Layout, catalog: PrefabCatalog) -> Floor:
    """Build an apartment, with its furniture from the catalog, and read its floor map and doors."""

    built = build_scene(layout, catalog)
    model = built.spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    floor_map = build_floor_map(model, data, STOWED_RADIUS + MAP_MARGIN)
    doors = {latch.name: read_door(model, data, latch) for latch in find_door_latches(model)}

    return Floor(built, model, data, floor_map, label_regions(floor_map), doors)


def door_opens(floor_map: FloorMap, regions: np.ndarray, door: DoorState, spots: list[Point]) -> bool:
    """Tell whether the robot, coming from each spot, can open the door and drive through it."""

    for spot in spots:
        # Where the robot parks to open the door from this side, and the straight drive up to it.
        pushing = door.depth_of(*spot) < 0
        stance, (facing_x, facing_y) = (lever_stance(door), door.opens_to) if pushing else parking_for_pull(door)
        run_up = (stance[0] - facing_x * STANCE_RUN_UP, stance[1] - facing_y * STANCE_RUN_UP)
        before, after = passage(door, pushing)
        if not all(connected(floor_map, regions, spot, goal) for goal in (run_up, stance, before)):
            return False

        # The drive through ends in the room on the far side, when there is one.
        far_side = [other for other in spots if (door.depth_of(*other) < 0) != pushing]
        if far_side and not connected(floor_map, regions, far_side[0], after):
            return False

    return True


def label_regions(floor_map: FloorMap) -> np.ndarray:
    """Number the open stretches of floor: free cells the robot can move between share a number, blocked cells
    get 0. Moves go to any of the eight neighboring cells, as the path planner's do."""

    regions = np.zeros(floor_map.blocked.shape, dtype=int)
    rows, columns = floor_map.blocked.shape
    count = 0
    for row, column in zip(*np.nonzero(~floor_map.blocked)):
        if regions[row, column]:
            continue
        count += 1
        regions[row, column] = count
        queue = deque([(row, column)])
        while queue:
            cell_row, cell_column = queue.popleft()
            for row_step, column_step in NEIGHBORS:
                near_row, near_column = cell_row + row_step, cell_column + column_step
                inside = 0 <= near_row < rows and 0 <= near_column < columns
                if inside and not floor_map.blocked[near_row, near_column] and not regions[near_row, near_column]:
                    regions[near_row, near_column] = count
                    queue.append((near_row, near_column))

    return regions


def connected(floor_map: FloorMap, regions: np.ndarray, start: Point, goal: Point) -> bool:
    """Tell whether the robot can drive from one spot to another: both lie on the same open stretch of floor."""

    start_cell, goal_cell = floor_map.cell_at(*start), floor_map.cell_at(*goal)
    if not (floor_map.is_free(*start_cell) and floor_map.is_free(*goal_cell)):
        return False

    return regions[start_cell] == regions[goal_cell]
