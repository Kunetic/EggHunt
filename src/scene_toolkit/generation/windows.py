"""Places an apartment's windows: in the rooms that need daylight, on their walls that face outside.

Each such wall gets one window in the middle, or two on a long wall, kept clear of the room's corners and of
doors to the outside. All windows of an apartment share one sill and one height, as they would in a real building.
All lengths are in meters.
"""

import random
from dataclasses import dataclass

from scene_toolkit.generation.apartment_settings import ApartmentSettings, draw
from scene_toolkit.generation.connections import PlannedDoor, end_margin
from scene_toolkit.generation.floor_plan import FloorPlan, window_stretches
from scene_toolkit.generation.plan_geometry import SAME, Stretch, overlap

WINDOW_GAP = 0.3  # Meters between two windows, and between a window and a door, along a wall.
WINDOW_TOP_GAP = 0.15  # Meters of wall kept above a window, below the ceiling.


@dataclass(frozen=True)
class PlannedWindow:
    """A window in the plan: its stretch of wall, and how high it starts and how tall it is."""

    id: str
    opening: Stretch
    sill: float
    height: float


def plan_windows(
    rng: random.Random, plan: FloorPlan, doors: list[PlannedDoor], wall_height: float, settings: ApartmentSettings
) -> list[PlannedWindow] | None:
    """Place the windows, or return None when a room that needs daylight can't get one."""

    sill = draw(rng, settings.window_sill)
    height = min(draw(rng, settings.window_height), round(wall_height - WINDOW_TOP_GAP - sill, 2))
    windows = []
    for room in plan.rooms:
        if not room.needs_daylight:
            continue
        room_windows = []
        for wall in window_stretches(room, plan.outline, plan.window_sides, settings):
            for free in free_parts(wall, doors, plan, settings):
                room_windows += windows_in(rng, free, wall.length, settings)
        if not room_windows:
            return None
        windows += room_windows

    return [PlannedWindow(f"window{number + 1}", opening, sill, height) for number, opening in enumerate(windows)]


def free_parts(wall: Stretch, doors: list[PlannedDoor], plan: FloorPlan, settings: ApartmentSettings) -> list[Stretch]:
    """Return the parts of a wall a window may take: clear of its corners, and of any door in it."""

    # Measure along the wall from its start: the corners take a margin, each door its width and a gap.
    taken = [
        (0.0, end_margin(wall.start, plan, settings)),
        (wall.length - end_margin(wall.end, plan, settings), wall.length),
    ]
    for door in doors:
        shared = overlap(wall, door.doorway)
        if shared:
            low, high = sorted((distance_along(wall, shared.start), distance_along(wall, shared.end)))
            taken.append((low - WINDOW_GAP, high + WINDOW_GAP))

    # What's between the taken parts is free.
    parts, start = [], 0.0
    for low, high in sorted(taken):
        if low - start > SAME:
            parts.append(Stretch(wall.point_at(start), wall.point_at(low), wall.facing))
        start = max(start, high)

    return parts


def distance_along(wall: Stretch, point: tuple[float, float]) -> float:
    """Return how far a point on a wall lies from the wall's start."""

    return abs(point[0] - wall.start[0]) + abs(point[1] - wall.start[1])


def windows_in(rng: random.Random, free: Stretch, wall_length: float, settings: ApartmentSettings) -> list[Stretch]:
    """Place one window in the middle of a free part of a wall, or two when it's long, or none when it's short."""

    # A wall is only partly window: the share setting caps how wide the windows get together.
    width = min(draw(rng, settings.window_width), free.length, settings.window_share * wall_length)
    if width < settings.window_width[0]:
        return []

    # Two windows when both fit with gaps around them, else one in the middle.
    if (
        free.length >= 2 * width + 3 * WINDOW_GAP
        and 2 * width <= settings.window_share * wall_length
        and rng.random() < 0.5
    ):
        gap = (free.length - 2 * width) / 3
        middles = [gap + width / 2, 2 * gap + 1.5 * width]
        return [
            Stretch(free.point_at(middle - width / 2), free.point_at(middle + width / 2), free.facing)
            for middle in middles
        ]
    middle = free.length / 2

    return [Stretch(free.point_at(middle - width / 2), free.point_at(middle + width / 2), free.facing)]
