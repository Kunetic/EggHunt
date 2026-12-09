"""Lays out an apartment's outline and rooms, as rectangles on the walls' center lines.

The plan is made in its own frame: the outline's short side runs along x, its long side along y.
The day zone (living room, kitchen, dining room) lies along the south side, across the whole width,
and the night zone (bedrooms, bathrooms, hallway) beyond it to the north. An L-shape cuts the north-east
corner off the outline, which leaves the night zone as a narrower wing.
Some sides of the outline face outside and may have windows; the others face neighbors.
A plan is kept only when every room is big enough, not too long and narrow, and gets daylight where it needs it.
The generator (see apartment_generator.py) turns the plan around at the end, so apartments face every way.
All lengths are in meters.
"""

import random
from dataclasses import dataclass

from scene_toolkit.generation.apartment_settings import ApartmentSettings, draw, draw_choice
from scene_toolkit.generation.corner_rooms import merge_corner_rooms
from scene_toolkit.generation.day_zone import day_zone_options
from scene_toolkit.generation.hallway_ends import give_hallway_ends
from scene_toolkit.generation.night_zone import place_night_zone
from scene_toolkit.generation.plan_geometry import (
    DIRECTIONS,
    SAME,
    Point,
    Rect,
    Stretch,
    outline_sides,
    outside_stretches,
)
from scene_toolkit.generation.room_program import PlacedRoom, RoomProgram, min_width, shortest_door_wall

WINDOW_MARGIN = 0.3  # Meters a window keeps from a room's corners.


@dataclass(frozen=True)
class FloorPlan:
    """An apartment's outline, the outline's sides that face outside, and its rooms."""

    blocks: list[Rect]  # The outline, as one rectangle, or two for an L-shape.
    outline: list[Stretch]  # The outline's sides, each facing outward.
    window_sides: set[Point]  # The directions of the sides that face outside.
    rooms: list[PlacedRoom]

    @property
    def l_shape(self) -> bool:
        """Tell whether the night wing is narrower than the day zone, which makes the outline an L."""

        return self.blocks[1].width < self.blocks[0].width - SAME


def plan_floor(rng: random.Random, program: RoomProgram, settings: ApartmentSettings) -> FloorPlan | None:
    """Lay out one apartment from its room program, or return None when this try doesn't work out."""

    # Draw the outline's size, and which of its sides face outside.
    width, depth = draw(rng, settings.width), draw(rng, settings.depth)
    window_sides = set(rng.sample(DIRECTIONS, draw_choice(rng, settings.window_sides)))

    # An L-shape fixes the night wing's size; a rectangle lets the night zone's rooms decide its depth.
    night_width, night_depth = width, None
    if rng.random() < settings.l_shape_chance:
        night_width = round(width - draw(rng, settings.l_cut, 0.01) * width, 1)
        night_depth = round(draw(rng, settings.l_cut, 0.01) * depth, 1)
    night_rooms = place_night_zone(rng, program.night, night_width, night_depth, window_sides, settings)
    if night_rooms is None:
        return None

    # The day zone takes the rest of the depth, and the night zone moves up beyond it.
    # A day zone bigger than the settings allow makes the outline shallower.
    zone_depth = max(room.main.y1 for room in night_rooms)
    largest_day_zone = draw(rng, settings.day_area, 1.0)
    day_zone = Rect(0.0, 0.0, width, round(min(depth - zone_depth, largest_day_zone / width), 2))
    depth = day_zone.y1 + zone_depth
    if day_zone.depth < settings.min_room_width:
        return None
    night_rooms = [shift_up(room, day_zone.y1) for room in night_rooms]
    blocks = [day_zone, Rect(0.0, day_zone.y1, night_width, depth)]
    outline = outline_sides(blocks)

    # Keep the first arrangement of the day zone that makes every room work, with some rooms merged into L-shapes
    # and some hallway ends given to the rooms beside them.
    for day_rooms in day_zone_options(rng, program.day, day_zone):
        rooms = merge_corner_rooms(
            rng, day_rooms + night_rooms, settings.corner_room_chance, shortest_door_wall(settings)
        )
        rooms = give_hallway_ends(
            rng,
            rooms,
            outline,
            settings.hallway_end_room_chance,
            shortest_door_wall(settings),
            lambda room: room_works(room, outline, window_sides, settings),
        )
        if all(room_works(room, outline, window_sides, settings) for room in rooms):
            return FloorPlan(blocks, outline, window_sides, rooms)

    return None


def shift_up(room: PlacedRoom, distance: float) -> PlacedRoom:
    """Move a room north by a distance."""

    parts = tuple(Rect(part.x0, part.y0 + distance, part.x1, part.y1 + distance) for part in room.parts)

    return PlacedRoom(room.name, room.kind, parts)


def room_works(room: PlacedRoom, outline: list[Stretch], window_sides: set[Point], settings: ApartmentSettings) -> bool:
    """Tell whether a room is wide enough, not too long for its width, and has a window side if it needs one.

    In a room shaped like an L, the limits hold for its main rectangle; the other only needs to be passable.
    """

    narrowest = settings.hallway_width[0] if room.kind == "hallway" else settings.min_small_room_width
    if any(part.short_side < narrowest - 1e-6 for part in room.parts):
        return False
    if room.kind == "hallway":
        return True
    if room.main.short_side < min_width(room.kind, settings) - 1e-6 or room.main.aspect > settings.max_aspect + 1e-6:
        return False

    return not room.needs_daylight or bool(window_stretches(room, outline, window_sides, settings))


def window_stretches(
    room: PlacedRoom, outline: list[Stretch], window_sides: set[Point], settings: ApartmentSettings
) -> list[Stretch]:
    """Return the parts of a room's sides that face outside and are long enough for a window."""

    shortest = settings.window_width[0] + 2 * WINDOW_MARGIN
    stretches = outside_stretches(room.parts, outline)

    return [stretch for stretch in stretches if stretch.facing in window_sides and stretch.length >= shortest]
