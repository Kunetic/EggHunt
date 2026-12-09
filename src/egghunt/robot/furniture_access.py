"""Tells which furniture in a generated apartment keeps the robot from getting where it must, for furnishing.

The apartment is built in MuJoCo with its furniture, and the robot's floor map read from it (see door_access.py).
Then, in the open stretch of floor that reaches most of the apartment (its home stretch):
- every room must have floor the robot can reach; otherwise the room's biggest piece goes;
- every door must still open, as door_access checks it; otherwise the biggest piece near it goes;
- every drawer must have the spot the robot parks at to pull it, as the hunt plans it; otherwise its piece goes;
- every volume on a top or shelf must have a spot beside one of its slot's edges to reach in from, as the hunt
  plans it for an egg there; otherwise the volume goes, and the piece stays.
"""

import math
from collections.abc import Callable

import numpy as np

from egghunt.robot.door_access import Floor, door_opens, read_floor
from egghunt.robot.egg_hunt_controller import DRAWER_GRIP_EXTENSION
from egghunt.robot.states.targets import STANCE_EXTENSION
from egghunt.robot.stretch_geometry import ARM_SIDE_REACH, TURNED_FORWARD_REACH, TURNED_SIDE_REACH
from egghunt.world.sim_reader import find_drawers, read_drawer
from scene_toolkit.generation.room_program import PlacedRoom
from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.layout.placed_objects import ObjectAnchor
from scene_toolkit.prefabs.prefab_info import PrefabCatalog

Point = tuple[float, float]
NEAR_DOOR = 2.0  # Meters around a door's middle where a piece may be what keeps it from opening.
LEAST_ROOM_FLOOR = 0.25  # Square meters of reachable floor a room needs, at the least.


def make_furniture_check(catalog: PrefabCatalog) -> Callable[[Layout, list[PlacedRoom]], set[str]]:
    """Return a check that names the pieces and volumes to take out of a furnished layout."""

    def check(layout: Layout, rooms: list[PlacedRoom]) -> set[str]:
        floor = read_floor(layout, catalog)
        home = home_stretch(floor, rooms)
        sizes = {item.id: footprint_area(catalog, item.prefab, item.params) for item in layout.objects}
        positions = {item_id: placed.position[:2] for item_id, placed in floor.built.objects.items()}

        blocked_rooms = [room for room in rooms if reachable_floor(floor, home, room) < LEAST_ROOM_FLOOR]
        dropped = {biggest(sizes, positions, lambda point, room=room: in_room(point, room)) for room in blocked_rooms}
        dropped |= blocked_doors(floor, home, rooms, sizes, positions)
        dropped |= blocked_drawers(floor, home)
        dropped |= unreachable_volumes(floor, home, layout)

        return dropped - {None}

    return check


def home_stretch(floor: Floor, rooms: list[PlacedRoom]) -> int:
    """Return the number of the open stretch of floor that covers the most of the rooms."""

    counts: dict[int, int] = {}
    for room in rooms:
        for region in room_regions(floor, room):
            counts[region] = counts.get(region, 0) + 1

    return max(counts, key=counts.get) if counts else 0


def room_regions(floor: Floor, room: PlacedRoom) -> list[int]:
    """Return the stretch number of every free cell inside a room."""

    regions = []
    for part in room.parts:
        (row_low, column_low), (row_high, column_high) = (
            floor.floor_map.cell_at(part.x0, part.y0),
            floor.floor_map.cell_at(part.x1, part.y1),
        )
        cells = floor.regions[max(row_low, 0) : row_high, max(column_low, 0) : column_high]
        regions += [int(region) for region in cells.ravel() if region]

    return regions


def reachable_floor(floor: Floor, home: int, room: PlacedRoom) -> float:
    """Return how much of a room's floor, in square meters, the robot can reach."""

    cells = sum(region == home for region in room_regions(floor, room))

    return cells * floor.floor_map.cell_size**2


def blocked_doors(
    floor: Floor, home: int, rooms: list[PlacedRoom], sizes: dict[str, float], positions: dict[str, tuple]
) -> set[str]:
    """Return the biggest piece near each door the robot can no longer open."""

    spots = {room.name: reachable_spot(floor, home, room) for room in rooms}
    dropped = set()
    for door in floor.doors.values():
        beside = [
            room for room in rooms for sign in (-1, 1) if in_room(stepped(door.middle, door.opens_to, 0.3 * sign), room)
        ]
        door_spots = [spots[room.name] for room in beside if spots[room.name]]
        if not door_opens(floor.floor_map, floor.regions, door, door_spots):
            dropped.add(biggest(sizes, positions, lambda point, door=door: math.dist(point, door.middle) < NEAR_DOOR))

    return dropped


def reachable_spot(floor: Floor, home: int, room: PlacedRoom) -> Point | None:
    """Return the reachable spot nearest the middle of a room's main rectangle, or None when there is none."""

    best, best_distance = None, math.inf
    for part in room.parts:
        for x in np.arange(part.x0, part.x1, floor.floor_map.cell_size):
            for y in np.arange(part.y0, part.y1, floor.floor_map.cell_size):
                distance = math.dist((x, y), room.main.center)
                if distance < best_distance and on_home(floor, home, (x, y)):
                    best, best_distance = (float(x), float(y)), distance

    return best


def blocked_drawers(floor: Floor, home: int) -> set[str]:
    """Return the pieces with a drawer the robot has no spot to pull open from."""

    dropped = set()
    for body, joint, handle in find_drawers(floor.model):
        drawer = read_drawer(floor.model, floor.data, body, joint, handle)
        # Where the hunt parks to grip a shut drawer's handle: out along the pull, and back along its own heading.
        pull_x, pull_y = drawer.pull
        out = TURNED_SIDE_REACH + DRAWER_GRIP_EXTENSION
        x = drawer.handle[0] + pull_x * out - pull_y * TURNED_FORWARD_REACH
        y = drawer.handle[1] + pull_y * out + pull_x * TURNED_FORWARD_REACH
        if not on_home(floor, home, (x, y)):
            dropped.add(floor.model.body(body).name.split("/")[0])

    return dropped


def unreachable_volumes(floor: Floor, home: int, layout: Layout) -> set[str]:
    """Return the volumes on tops and shelves without a spot beside their slot to reach in from."""

    dropped = set()
    for volume in layout.volumes:
        anchor = volume.anchor
        if not isinstance(anchor, ObjectAnchor) or anchor.slot is None or anchor.slot.startswith("drawer_"):
            continue
        slot = floor.built.objects[anchor.object].slots[anchor.slot]
        if not any(on_home(floor, home, spot) for spot in reach_spots(slot)):
            dropped.add(volume.id)

    return dropped


def reach_spots(slot) -> list[Point]:
    """Return where the robot parks to reach into a slot across each of its four edges, as the hunt plans it."""

    spots = []
    for axis in (0, 1):
        for sign in (-1, 1):
            edge = slot.center + slot.rotation[:, axis] * sign * slot.half_size[axis]
            outward = slot.rotation[:2, axis] * sign
            distance = ARM_SIDE_REACH + STANCE_EXTENSION
            spots.append((float(edge[0] + outward[0] * distance), float(edge[1] + outward[1] * distance)))

    return spots


def on_home(floor: Floor, home: int, point: Point) -> bool:
    """Tell whether a spot is free floor on the home stretch."""

    cell = floor.floor_map.cell_at(*point)

    return floor.floor_map.is_free(*cell) and floor.regions[cell] == home


def in_room(point: Point, room: PlacedRoom) -> bool:
    """Tell whether a spot lies inside a room."""

    return any(part.contains(point) for part in room.parts)


def stepped(point: Point, direction: Point, distance: float) -> Point:
    return point[0] + direction[0] * distance, point[1] + direction[1] * distance


def biggest(sizes: dict[str, float], positions: dict[str, tuple], where: Callable[[Point], bool]) -> str | None:
    """Return the piece with the largest footprint among those standing where a test says, or None."""

    candidates = [item_id for item_id, position in positions.items() if where(position)]

    return max(candidates, key=lambda item_id: sizes.get(item_id, 0.0)) if candidates else None


def footprint_area(catalog: PrefabCatalog, prefab: str, params: dict) -> float:
    """Return the floor area a prefab covers, in square meters."""

    min_x, max_x, min_y, max_y = catalog.describe(prefab, params).footprint

    return (max_x - min_x) * (max_y - min_y)
