"""Keeps hallways from ending in a stretch that leads nowhere.

A hallway that runs to the outline has an end with no way on. By chance, the room alongside the hallway that
reaches that end takes in the hallway's end piece over its own length: the room grows into a plain rectangle that
reaches into the old hallway, and the hallway now ends at the room's side, where the room gets its door. Day rooms
come first, so a kitchen or dining room may start where the hallway ends, with the living room around it.
Where an end stays, the door nearest it is placed toward it (see connections.py), so no long stretch of hallway
is left without a door.
All lengths are in meters.
"""

import random
from collections.abc import Callable
from dataclasses import replace

from scene_toolkit.generation.plan_geometry import SAME, Rect, Stretch, on_stretch, shared_stretch
from scene_toolkit.generation.room_program import PlacedRoom

DAY_KINDS = ("living", "kitchen", "dining")
DOOR_SPARE = 0.01  # Meters to spare beside the grown room's door in the new end wall, against rounding.
SHORTEST_HALLWAY = 1.5  # How many of the shortest door walls long a shortened hallway stays, at the least.


def give_hallway_ends(
    rng: random.Random,
    rooms: list[PlacedRoom],
    outline: list[Stretch],
    chance: float,
    shortest_door: float,
    works: Callable[[PlacedRoom], bool],
) -> list[PlacedRoom]:
    """Let a room alongside the hallway take in each of its ends on the outline, each end by chance, when every room
    that opens onto the hallway still can and the grown room works. A hallway that loses its only side outside
    leaves the front door to the living room (see connections.py)."""

    rooms = list(rooms)
    ends = open_ends(rooms, outline)
    rng.shuffle(ends)
    for end in ends:
        if rng.random() >= chance:
            continue
        hallway = next(room for room in rooms if room.kind == "hallway")
        candidates = [room for room in rooms if len(room.parts) == 1 and reaches(room.parts[0], hallway.parts[0], end)]
        rng.shuffle(candidates)
        candidates.sort(key=lambda room: room.kind not in DAY_KINDS)
        for room in candidates:
            changed = take_end(rooms, hallway, room, end, shortest_door, works)
            if changed:
                rooms = changed
                break

    return rooms


def open_ends(rooms: list[PlacedRoom], outline: list[Stretch]) -> list[Stretch]:
    """Return the ends of a plain rectangular hallway, its short sides, that lie on the outline."""

    hallway = next((room for room in rooms if room.kind == "hallway"), None)
    if hallway is None or len(hallway.parts) != 1:
        return []
    rect = hallway.parts[0]
    along_x = rect.width >= rect.depth
    ends = [side for side in rect.sides() if (side.facing[0] != 0) == along_x]

    return [end for end in ends if any(on_stretch(end.start, side) and on_stretch(end.end, side) for side in outline)]


def reaches(part: Rect, hallway: Rect, end: Stretch) -> bool:
    """Tell whether a rectangle lies alongside the hallway, on one of its long sides, from the end partway along."""

    if end.facing[0] != 0:  # The hallway runs along x.
        beside = abs(part.y1 - hallway.y0) < SAME or abs(part.y0 - hallway.y1) < SAME
        from_end = abs(part.x0 - hallway.x0) < SAME if end.facing[0] < 0 else abs(part.x1 - hallway.x1) < SAME
        partway = hallway.x0 < part.x0 - SAME or part.x1 < hallway.x1 - SAME
    else:
        beside = abs(part.x1 - hallway.x0) < SAME or abs(part.x0 - hallway.x1) < SAME
        from_end = abs(part.y0 - hallway.y0) < SAME if end.facing[1] < 0 else abs(part.y1 - hallway.y1) < SAME
        partway = hallway.y0 < part.y0 - SAME or part.y1 < hallway.y1 - SAME

    return beside and from_end and partway


def take_end(
    rooms: list[PlacedRoom],
    hallway: PlacedRoom,
    room: PlacedRoom,
    end: Stretch,
    shortest_door: float,
    works: Callable[[PlacedRoom], bool],
) -> list[PlacedRoom] | None:
    """Return the rooms with the room grown over the hallway's end and the hallway shortened, or None when that
    would leave a room without its door onto the hallway, the hallway too short, or the grown room not working."""

    hall, part = hallway.parts[0], room.parts[0]
    if end.facing[0] != 0:
        grown = Rect(part.x0, min(part.y0, hall.y0), part.x1, max(part.y1, hall.y1))
        shortened = (
            Rect(part.x1, hall.y0, hall.x1, hall.y1) if end.facing[0] < 0 else Rect(hall.x0, hall.y0, part.x0, hall.y1)
        )
    else:
        grown = Rect(min(part.x0, hall.x0), part.y0, max(part.x1, hall.x1), part.y1)
        shortened = (
            Rect(hall.x0, part.y1, hall.x1, hall.y1) if end.facing[1] < 0 else Rect(hall.x0, hall.y0, hall.x1, part.y0)
        )

    # The hallway keeps some length, and its new end is long enough for the grown room's door.
    if (
        max(shortened.width, shortened.depth) < SHORTEST_HALLWAY * shortest_door
        or shortened.short_side < shortest_door + DOOR_SPARE
    ):
        return None
    new_room = replace(room, parts=(grown,), opens_to_hallway=True)
    new_hallway = replace(hallway, parts=(shortened,))
    if not works(new_room):
        return None

    # Every room that opens onto the hallway still shares a door's wall with it, and some day room borders it.
    def door_wall(first: Rect, second: Rect) -> bool:
        stretch = shared_stretch(first, second)
        return stretch is not None and stretch.length >= shortest_door - SAME

    others = [other for other in rooms if other is not room and other is not hallway]
    for other in others:
        needs_hallway = other.private or other.opens_to_hallway
        had_door = any(door_wall(p, hall) for p in other.parts)
        if needs_hallway and had_door and not any(door_wall(p, shortened) for p in other.parts):
            return None
    day_rooms = [other for other in [*others, new_room] if other.kind in DAY_KINDS]
    if not any(door_wall(p, shortened) for other in day_rooms for p in other.parts):
        return None

    return [new_room if other is room else new_hallway if other is hallway else other for other in rooms]
