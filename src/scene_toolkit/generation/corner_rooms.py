"""Turns some pairs of neighboring rooms into one room shaped like an L.

The floor plan (see floor_plan.py) lays out every room as a rectangle. Afterwards, by chance, a room takes in a
neighbor that sits against part of one of its sides, at a corner, so together they form an L:
- a living room takes in the dining room, or the kitchen, and wraps around the other one;
- a bedroom takes in a storage room, as a nook;
- the hallway takes in a storage room, and turns a corner.
The room keeps its kind; no wall is built between its two rectangles (see wall_builder.py).

In a real home an L usually comes from a room that juts into the space from elsewhere, so the room in the L's
inner corner (the room it wraps around) must border the hallway, and it gets a door onto it. An L never wraps
around a room tucked into an outer corner of the apartment.
"""

import random
from dataclasses import replace
from itertools import pairwise

from scene_toolkit.generation.plan_geometry import SAME, Rect, rooms_shared_stretch, shared_stretch
from scene_toolkit.generation.room_program import PlacedRoom

# The kinds of room that may take in a neighbor, and the kinds they may take in.
TAKES_IN = {"living": ("dining", "kitchen"), "bedroom": ("storage",), "hallway": ("storage",)}


def merge_corner_rooms(
    rng: random.Random, rooms: list[PlacedRoom], chance: float, shortest_door: float
) -> list[PlacedRoom]:
    """Merge some pairs of rooms that form an L together, each pair by chance; every room joins one merge at most.

    In an apartment with a hallway, a merge only happens when the room the L wraps around shares at least the
    shortest wall a door fits in with the hallway; that room then opens onto the hallway.
    """

    rooms = list(rooms)
    pairs = [(first, second) for first in rooms for second in rooms if can_merge(first, second)]
    rng.shuffle(pairs)
    for first, second in pairs:
        if first not in rooms or second not in rooms or rng.random() >= chance:
            continue
        merged = PlacedRoom(merged_name(first, second), first.kind, first.parts + second.parts)
        others = [room for room in rooms if room not in (first, second)]
        hallway = (
            merged if merged.kind == "hallway" else next((room for room in others if room.kind == "hallway"), None)
        )
        wrapped = wrapped_room(merged, others)
        if hallway is not None and wrapped is not None:
            shared = rooms_shared_stretch(hallway.parts, wrapped.parts)
            if shared is None or shared.length < shortest_door - SAME:
                continue
            rooms[rooms.index(wrapped)] = replace(wrapped, opens_to_hallway=True)
        rooms[rooms.index(first)] = merged
        rooms.remove(second)

    return rooms


def wrapped_room(merged: PlacedRoom, others: list[PlacedRoom]) -> PlacedRoom | None:
    """Return the room in an L's inner corner, or None when the corner is outside (an L-shaped apartment's own).

    The L's bounding box less its two rectangles leaves a notch. The notch's one corner off the box's edges is the
    L's inner corner, and the room just inside the notch from there is the one the L wraps around.
    """

    xs = sorted({x for part in merged.parts for x in (part.x0, part.x1)})
    ys = sorted({y for part in merged.parts for y in (part.y0, part.y1)})
    for x0, x1 in pairwise(xs):
        for y0, y1 in pairwise(ys):
            middle = ((x0 + x1) / 2, (y0 + y1) / 2)
            if any(part.contains(middle) for part in merged.parts):
                continue
            # The notch: its corner off the bounding box's edges is the inner corner; step a little into the notch.
            corner = (x0 if x0 not in (xs[0], xs[-1]) else x1, y0 if y0 not in (ys[0], ys[-1]) else y1)
            inside = (corner[0] + 0.01 * (middle[0] - corner[0]), corner[1] + 0.01 * (middle[1] - corner[1]))
            return next((room for room in others if any(part.contains(inside) for part in room.parts)), None)

    return None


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
