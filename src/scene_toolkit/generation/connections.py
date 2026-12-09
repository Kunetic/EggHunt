"""Decides where an apartment's doors go: between which rooms, and where along the wall they share.

Every room must be reachable from the front door, and the private rooms (bedrooms, bathrooms, storage)
must not be walked through to reach another room, so each of them gets exactly one door:
to the hallway when it borders it, else to a day room. The day rooms get a door wherever they border each other,
and the hallway gets one to the day room it shares the longest wall with, and to every day room that juts in
from the hallway side (see corner_rooms.py and hallway_ends.py).
The front door leads into the hallway, or else the living room, through a side facing neighbors when there is one.
By chance, a back door leads from the living room or kitchen to a side facing outside.
Which way each door opens is chosen later (see apartment_generator.py), from the choices listed here.
All lengths are in meters.
"""

import math
import random
from dataclasses import dataclass

from scene_toolkit.generation.apartment_settings import ApartmentSettings, draw
from scene_toolkit.generation.floor_plan import FloorPlan
from scene_toolkit.generation.hallway_ends import open_ends
from scene_toolkit.generation.plan_geometry import (
    Point,
    Stretch,
    on_stretch,
    outside_stretches,
    overlap,
    rooms_shared_stretch,
)
from scene_toolkit.generation.room_program import PlacedRoom, shortest_door_wall
from scene_toolkit.scene.doors import CASING_WIDTH

DAY_KINDS = ("living", "kitchen", "dining")


@dataclass(frozen=True)
class PlannedDoor:
    """A doorway in the plan, the rooms on its two sides, and the ways its leaf may hang, best first.

    The doorway faces from its first room toward its second; an outside door has no second room.
    Each choice says whether the hinge is at the doorway's start, and whether the leaf opens the way it faces.
    """

    id: str
    doorway: Stretch
    rooms: tuple[str, str | None]
    choices: list[tuple[bool, bool]]


def plan_doors(rng: random.Random, plan: FloorPlan, settings: ApartmentSettings) -> list[PlannedDoor] | None:
    """Place every door of the plan, or return None when some room can't get the door it needs."""

    rooms = {room.name: room for room in plan.rooms}
    pairs = inner_door_pairs(plan.rooms, shortest_door_wall(settings))
    if pairs is None or not all_reachable(rooms, pairs):
        return None

    doors = []
    toward = toward_hallway_ends(plan, pairs)
    for first, second in pairs:
        shared = rooms_shared_stretch(rooms[first].parts, rooms[second].parts)
        doorway = place_doorway(rng, shared, plan, settings, toward.get((first, second)))
        if doorway is None:
            return None
        choices = door_choices(rng, rooms, first, second)
        doors.append(PlannedDoor(f"door{len(doors) + 1}", doorway, (first, second), choices))

    # The front door is a must; the back door only comes by chance.
    front = place_outside_door(rng, plan, settings, front_door_spots(plan), f"door{len(doors) + 1}")
    if front is None:
        return None
    doors.append(front)
    if rng.random() < settings.back_door_chance:
        # Never in the same stretch of wall as the front door.
        spots = [(room, wall) for room, wall in back_door_spots(plan) if not overlap(wall, front.doorway)]
        back = place_outside_door(rng, plan, settings, spots, f"door{len(doors) + 1}")
        doors += [back] if back else []

    return doors


def inner_door_pairs(rooms: list[PlacedRoom], shortest: float) -> list[tuple[str, str]] | None:
    """Return the pairs of rooms that get a door between them, or None when a private room borders no other room.

    Rooms count as bordering each other when they share at least the shortest stretch of wall a door fits in.
    """

    def touch(first: PlacedRoom, second: PlacedRoom) -> bool:
        shared = rooms_shared_stretch(first.parts, second.parts)
        return shared is not None and shared.length >= shortest

    day = [room for room in rooms if room.kind in DAY_KINDS]
    hallway = next((room for room in rooms if room.kind == "hallway"), None)
    pairs = [(a.name, b.name) for number, a in enumerate(day) for b in day[number + 1 :] if touch(a, b)]

    # The hallway opens onto the day room it shares the longest wall with.
    if hallway:
        bordering = [room for room in day if touch(hallway, room)]
        if not bordering:
            return None
        widest = max(bordering, key=lambda room: rooms_shared_stretch(hallway.parts, room.parts).length)
        pairs.append((widest.name, hallway.name))

        # A day room that juts in from the hallway side opens onto it as well.
        pairs += [(room.name, hallway.name) for room in bordering if room.opens_to_hallway and room is not widest]

    # Each private room opens onto the hallway, or onto the day room it shares the longest wall with.
    for room in rooms:
        if room.private:
            public = [other for other in ([hallway] if hallway else []) + day if other and touch(room, other)]
            if not public:
                return None
            if public[0] is not hallway:
                public.sort(key=lambda other: -rooms_shared_stretch(room.parts, other.parts).length)
            pairs.append((public[0].name, room.name))

    return pairs


def all_reachable(rooms: dict[str, PlacedRoom], pairs: list[tuple[str, str]]) -> bool:
    """Tell whether the doors join all the rooms together."""

    reached, frontier = set(), [next(iter(rooms))]
    while frontier:
        name = frontier.pop()
        if name not in reached:
            reached.add(name)
            frontier += [b if a == name else a for a, b in pairs if name in (a, b)]

    return reached == set(rooms)


def door_choices(rng: random.Random, rooms: dict[str, PlacedRoom], first: str, second: str) -> list[tuple[bool, bool]]:
    """List the ways a door's leaf may hang, best first: opening into a private room, away from the hallway,
    otherwise either way, with the hinge on either side."""

    if rooms[second].private or rooms[first].kind == "hallway":
        into_second = True
    elif rooms[first].private or rooms[second].kind == "hallway":
        into_second = False
    else:
        into_second = rng.random() < 0.5
    hinges = [True, False]
    rng.shuffle(hinges)

    return [(hinge, into_second) for hinge in hinges] + [(hinge, not into_second) for hinge in hinges]


def toward_hallway_ends(plan: FloorPlan, pairs: list[tuple[str, str]]) -> dict[tuple[str, str], Point]:
    """For each end of the hallway on the outline, find the door onto the hallway nearest it, and give the end's
    middle, for that door to go toward it, so the hallway doesn't run on past its last door."""

    rooms = {room.name: room for room in plan.rooms}
    toward = {}
    for end in open_ends(plan.rooms, plan.outline):
        middle = ((end.start[0] + end.end[0]) / 2, (end.start[1] + end.end[1]) / 2)
        nearest, best = None, math.inf
        for pair in pairs:
            # Each end gets its own door: one door can't go toward both ends.
            if "hallway" not in (rooms[pair[0]].kind, rooms[pair[1]].kind) or pair in toward:
                continue
            wall = rooms_shared_stretch(rooms[pair[0]].parts, rooms[pair[1]].parts)
            distance = min(math.dist(wall.start, middle), math.dist(wall.end, middle)) if wall else math.inf
            if distance < best:
                nearest, best = pair, distance
        if nearest:
            toward[nearest] = middle

    return toward


def place_doorway(
    rng: random.Random,
    wall: Stretch | None,
    plan: FloorPlan,
    settings: ApartmentSettings,
    toward: Point | None = None,
) -> Stretch | None:
    """Pick a doorway along a shared stretch of wall, clear of the walls at its ends, or return None if none fits.
    Given a point to go toward, the doorway goes to the end of the stretch nearest it."""

    if wall is None:
        return None

    # Keep the casing and a gap clear of the walls that meet the stretch at its ends.
    margins = [end_margin(point, plan, settings) for point in (wall.start, wall.end)]
    room = wall.length - sum(margins)
    if room < settings.door_width[0]:
        return None
    width = min(draw(rng, settings.door_width, 0.01), round(room - 0.005, 2))
    low, high = margins[0], wall.length - margins[1] - width
    if toward is None:
        start = round(rng.uniform(low, high), 2)
    else:
        start = round(low if math.dist(wall.start, toward) <= math.dist(wall.end, toward) else high, 2)

    return Stretch(wall.point_at(start), wall.point_at(start + width), wall.facing)


def end_margin(point: Point, plan: FloorPlan, settings: ApartmentSettings) -> float:
    """Return how far a doorway or window keeps from a wall end: half the wall meeting it there, then the casing
    and a gap."""

    on_outline = any(on_stretch(point, side) for side in plan.outline)
    thickness = settings.outer_thickness if on_outline else settings.inner_thickness

    return thickness / 2 + CASING_WIDTH + settings.door_corner_gap


def front_door_spots(plan: FloorPlan) -> list[tuple[PlacedRoom, Stretch]]:
    """List where the front door may go, best first: the hallway, then the living room, on sides facing
    neighbors before sides facing outside."""

    rooms = [room for kind in ("hallway", "living") for room in plan.rooms if room.kind == kind]
    spots = [(room, stretch) for room in rooms for stretch in outside_stretches(room.parts, plan.outline)]

    return sorted(spots, key=lambda spot: (spot[0].kind != "hallway", spot[1].facing in plan.window_sides))


def back_door_spots(plan: FloorPlan) -> list[tuple[PlacedRoom, Stretch]]:
    """List where a back door may go: the living room's or kitchen's sides facing outside."""

    rooms = [room for room in plan.rooms if room.kind in ("living", "kitchen")]
    stretches = [(room, stretch) for room in rooms for stretch in outside_stretches(room.parts, plan.outline)]

    return [(room, stretch) for room, stretch in stretches if stretch.facing in plan.window_sides]


def place_outside_door(
    rng: random.Random,
    plan: FloorPlan,
    settings: ApartmentSettings,
    spots: list[tuple[PlacedRoom, Stretch]],
    door_id: str,
) -> PlannedDoor | None:
    """Place a door to the outside at the first spot it fits, opening inward by preference."""

    for room, wall in spots:
        doorway = place_doorway(rng, wall, plan, settings)
        if doorway:
            hinges = [True, False]
            rng.shuffle(hinges)
            choices = [(hinge, False) for hinge in hinges] + [(hinge, True) for hinge in hinges]
            return PlannedDoor(door_id, doorway, (room.name, None), choices)

    return None
