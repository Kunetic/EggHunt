"""Turns some pairs of neighboring rooms into one room shaped like an L.

The floor plan (see floor_plan.py) lays out every room as a rectangle. Afterwards, by chance, a room takes in a
neighbor that sits against part of one of its sides, at a corner, so together they form an L:
- a living room takes in the dining room, or the kitchen, and wraps around the other one;
- a bedroom takes in a storage room, as a nook;
- the hallway takes in a storage room, and turns a corner.
The room keeps its kind; no wall is built between its two rectangles (see wall_builder.py).
"""

import random

from scene_toolkit.generation.plan_geometry import SAME, Rect, shared_stretch
from scene_toolkit.generation.room_program import PlacedRoom

# The kinds of room that may take in a neighbor, and the kinds they may take in.
TAKES_IN = {"living": ("dining", "kitchen"), "bedroom": ("storage",), "hallway": ("storage",)}


def merge_corner_rooms(rng: random.Random, rooms: list[PlacedRoom], chance: float) -> list[PlacedRoom]:
    """Merge some pairs of rooms that form an L together, each pair by chance; every room joins one merge at most."""

    rooms = list(rooms)
    pairs = [(first, second) for first in rooms for second in rooms if can_merge(first, second)]
    rng.shuffle(pairs)
    for first, second in pairs:
        if first in rooms and second in rooms and rng.random() < chance:
            index = rooms.index(first)
            rooms[index] = PlacedRoom(merged_name(first, second), first.kind, first.parts + second.parts)
            rooms.remove(second)

    return rooms


def can_merge(first: PlacedRoom, second: PlacedRoom) -> bool:
    """Tell whether the first room may take in the second: the right kinds, both plain rectangles, forming an L."""

    if second.kind not in TAKES_IN.get(first.kind, ()) or len(first.parts) > 1 or len(second.parts) > 1:
        return False

    return forms_l(first.parts[0], second.parts[0])


def forms_l(first: Rect, second: Rect) -> bool:
    """Tell whether two touching rectangles together form an L: they touch from a corner they share, along all of
    the shorter side and part of the longer one."""

    shared = shared_stretch(first, second)
    if shared is None:
        return False

    # Shorter than the longer side it lies on (else they'd form a rectangle), from a corner of both rectangles.
    along_y = shared.facing[0] != 0
    first_side, second_side = (first.depth, second.depth) if along_y else (first.width, second.width)
    shorter = shared.length < max(first_side, second_side) - SAME

    return shorter and any(is_corner(point, first) and is_corner(point, second) for point in (shared.start, shared.end))


def is_corner(point: tuple[float, float], rect: Rect) -> bool:
    """Tell whether a point is one of a rectangle's corners."""

    near_x = min(abs(point[0] - rect.x0), abs(point[0] - rect.x1)) < SAME
    near_y = min(abs(point[1] - rect.y0), abs(point[1] - rect.y1)) < SAME

    return near_x and near_y


def merged_name(first: PlacedRoom, second: PlacedRoom) -> str:
    """Name the merged room: a living room shows what it took in, other rooms keep their own name."""

    return f"{first.name}_{second.kind}" if first.kind == "living" else first.name
