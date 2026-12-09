"""The floor space of one room, as furnishing sees it: where furniture may stand and where it may not.

Everything is an upright rectangle on the floor plan, since generated walls run along x or y and furniture is
only ever turned by quarter turns. Furniture must stand inside one of the room's rectangles, off the walls, and
out of the zones kept clear: a strip in front of every doorway, on both sides, where the robot drives through
and the door swings. Tall pieces, like bookcases and wardrobes, must also stay out of the strip in front of
a window; lower ones, like a bed or a couch, may stand under it.
All lengths are in meters.
"""

import math
from dataclasses import dataclass

from scene_toolkit.generation.plan_geometry import Rect
from scene_toolkit.generation.room_program import PlacedRoom
from scene_toolkit.layout.layout_file import Layout, Opening, Wall
from scene_toolkit.placement.poses import Pose

# Meters kept clear in front of a doorway: on the side its door opens to, the robot drives a leaf's width and its
# own radius past the doorway after pushing the door; on the other side it parks and runs up to open it.
DOOR_CLEAR_OPENING_SIDE = 1.6
DOOR_CLEAR = 1.1
DOOR_CLEAR_SIDE = 0.2  # Meters kept clear beside a doorway, along the wall.
WINDOW_CLEAR = 0.6  # Meters in front of a window where no tall piece may stand.
TALL = 1.2  # Meters; a piece taller than this would block a window.


@dataclass(frozen=True)
class RoomSpace:
    """A room's rectangles, and what furniture must keep out of."""

    parts: tuple[Rect, ...]
    walls: list[Rect]
    doors: list[Rect]
    windows: list[Rect]  # The strip in front of each window.


def room_space(layout: Layout, room: PlacedRoom, tight: bool = False) -> RoomSpace:
    """Gather what furniture in a room must keep out of: walls, doorways and windows. A tight space keeps only the
    shorter strip on both sides of each door, for a piece the room must have that fits nowhere else; the robot's
    check then tells whether the door still works."""

    opening_side = DOOR_CLEAR if tight else DOOR_CLEAR_OPENING_SIDE

    walls = {wall.id: wall for wall in layout.walls}
    doors, windows = [], []
    for opening in layout.openings:
        if opening.type == "door":
            depths = (opening_side, DOOR_CLEAR) if opening.swing == "left" else (DOOR_CLEAR, opening_side)
            doors.append(opening_zone(layout, walls[opening.wall], opening, depths, DOOR_CLEAR_SIDE))
        else:
            windows.append(opening_zone(layout, walls[opening.wall], opening, (WINDOW_CLEAR, WINDOW_CLEAR), 0.0))

    return RoomSpace(room.parts, [wall_rect(layout, wall) for wall in layout.walls], doors, windows)


def wall_rect(layout: Layout, wall: Wall) -> Rect:
    """Return the floor a wall covers, reaching half its thickness past its ends, into the corners."""

    start, end = layout.wall_ends(wall)
    half = wall.thickness / 2

    return Rect(
        min(start.x, end.x) - half, min(start.y, end.y) - half, max(start.x, end.x) + half, max(start.y, end.y) + half
    )


def opening_zone(layout: Layout, wall: Wall, opening: Opening, depths: tuple[float, float], side: float) -> Rect:
    """Return the floor in front of a door or window, on both sides of its wall: as wide as the opening plus a
    margin each side, and reaching out from the wall's left and right faces by the two depths."""

    start, end = layout.wall_ends(wall)
    length = layout.wall_length(wall)
    along = ((end.x - start.x) / length, (end.y - start.y) / length)
    left = (-along[1], along[0])

    # The opening's ends along the wall, each pushed out past both faces.
    corners = []
    for distance in (opening.offset - side, opening.offset + opening.width + side):
        x, y = start.x + along[0] * distance, start.y + along[1] * distance
        for sign, depth in ((1, depths[0]), (-1, depths[1])):
            reach = sign * (wall.thickness / 2 + depth)
            corners.append((x + left[0] * reach, y + left[1] * reach))
    xs, ys = [x for x, _ in corners], [y for _, y in corners]

    return Rect(min(xs), min(ys), max(xs), max(ys))


def footprint_rect(pose: Pose, footprint: tuple[float, float, float, float]) -> Rect:
    """Return the floor a piece covers, from its pose and its footprint in its own frame."""

    min_x, max_x, min_y, max_y = footprint
    corners = [turned(x, y, pose) for x in (min_x, max_x) for y in (min_y, max_y)]
    xs, ys = [x for x, _ in corners], [y for _, y in corners]

    return Rect(min(xs), min(ys), max(xs), max(ys))


def front_zone(pose: Pose, footprint: tuple[float, float, float, float], depth: float) -> Rect | None:
    """Return the floor in front of a piece, a depth out from its front (its own -y side), as wide as it is."""

    if depth <= 0:
        return None
    min_x, max_x, min_y, _ = footprint

    return footprint_rect(pose, (min_x, max_x, min_y - depth, min_y))


def turned(x: float, y: float, pose: Pose) -> tuple[float, float]:
    """Place a point of a piece's own frame on the floor plan, by the piece's pose."""

    cos, sin = math.cos(pose.yaw), math.sin(pose.yaw)

    return pose.x + x * cos - y * sin, pose.y + x * sin + y * cos


def overlaps(first: Rect, second: Rect) -> bool:
    """Tell whether two rectangles share some floor, not just an edge."""

    margin = 1e-6
    return (
        first.x0 < second.x1 - margin
        and second.x0 < first.x1 - margin
        and first.y0 < second.y1 - margin
        and second.y0 < first.y1 - margin
    )


def inside_room(rect: Rect, space: RoomSpace) -> bool:
    """Tell whether a rectangle lies within one of the room's rectangles."""

    margin = 1e-6
    return any(
        part.x0 - margin <= rect.x0
        and rect.x1 <= part.x1 + margin
        and part.y0 - margin <= rect.y0
        and rect.y1 <= part.y1 + margin
        for part in space.parts
    )


def free_of(rect: Rect, space: RoomSpace, height: float, taken: list[Rect]) -> bool:
    """Tell whether a piece's floor stays inside the room and clear of walls, doorways and taken floor, and, for a
    tall piece, of the floor before windows."""

    blocked = [*space.walls, *space.doors, *taken]
    blocked += space.windows if height > TALL else []

    return inside_room(rect, space) and not any(overlaps(rect, other) for other in blocked)
