"""Edits the things in a layout other than walls: doors, windows and objects.

It also offers one delete that works for anything with an id, so the editor
doesn't need to know what kind of item is selected.
Every function returns a new layout; the old one is left unchanged.
"""

from collections.abc import Callable
from dataclasses import replace
from typing import TypeVar

from scene_toolkit.layout.layout_file import Layout, Opening
from scene_toolkit.layout.placed_objects import FloorAnchor, PlacedObject, WallAnchor
from scene_toolkit.layout.snapping import GRID_SIZE, find_nearest_wall
from scene_toolkit.layout.wall_edits import delete_node, delete_wall, find_wall

# Sizes of new doors and windows, in meters.
OPENING_DEFAULTS = {
    "door": {"width": 0.9, "height": 2.1, "sill": 0.0},
    "window": {"width": 1.2, "height": 1.0, "sill": 0.9},
}
MIN_OPENING_WIDTH = 0.3

# Anything with an x, y position and a rotation, like an object's anchor or the robot's start spot.
Placed = TypeVar("Placed")

# Turned items snap to multiples of this many degrees when they're within the tolerance.
ANGLE_STEP = 45
ANGLE_TOLERANCE = 5


def add_opening(layout: Layout, opening_type: str, x: float, y: float, snap_radius: float) -> Layout:
    """Put a new door or window in the wall closest to a point, centered on that point.

    Near a wall's end the opening slides inward so it stays inside the wall.
    """

    if opening_type not in OPENING_DEFAULTS:
        raise ValueError(f"Unknown opening type {opening_type}")

    # Find the wall that was clicked.
    hit = find_nearest_wall(layout, x, y, snap_radius)
    if hit is None:
        raise ValueError(f"Click on a wall to place a {opening_type}")
    wall, along = hit

    # Center the opening on the click, rounded to the grid, but keep it inside the wall.
    size = OPENING_DEFAULTS[opening_type]
    length = layout.wall_length(wall)
    if size["width"] > length:
        raise ValueError(f"This wall is too short for a {opening_type}")
    center = round(along / GRID_SIZE) * GRID_SIZE
    offset = min(max(center - size["width"] / 2, 0.0), length - size["width"])

    opening = Opening(id=layout.new_id(opening_type), type=opening_type, wall=wall.id, offset=round(offset, 6), **size)

    return replace(layout, openings=[*layout.openings, opening])


def move_opening(layout: Layout, opening_id: str, offset: float) -> Layout:
    """Slide a door or window along its wall, keeping its width.

    The new offset is rounded to the grid and kept inside the wall.
    """

    opening = find_opening(layout, opening_id)
    length = layout.wall_length(find_wall(layout, opening.wall))
    offset = min(max(round(offset / GRID_SIZE) * GRID_SIZE, 0.0), length - opening.width)

    return replace_opening(layout, replace(opening, offset=round(offset, 6)))


def resize_opening(layout: Layout, opening_id: str, near: float, far: float) -> Layout:
    """Set where a door or window starts and ends along its wall.

    Both ends are rounded to the grid and kept inside the wall.
    """

    opening = find_opening(layout, opening_id)
    length = layout.wall_length(find_wall(layout, opening.wall))

    # Round both ends, keep them inside the wall, and accept them in either order.
    near, far = sorted(min(max(round(end / GRID_SIZE) * GRID_SIZE, 0.0), length) for end in (near, far))
    if far - near < MIN_OPENING_WIDTH:
        raise ValueError(f"A {opening.type} must be at least {MIN_OPENING_WIDTH} m wide")

    return replace_opening(layout, replace(opening, offset=round(near, 6), width=round(far - near, 6)))


def move_item(layout: Layout, item_id: str, delta_x: float, delta_y: float) -> Layout:
    """Shift an object that stands on the floor, keeping its rotation."""

    def move(item: PlacedObject) -> PlacedObject:
        if not isinstance(item.anchor, FloorAnchor):
            raise ValueError(f"{item.id} is anchored to something else and can't be moved on its own yet")
        return replace(item, anchor=shifted(item.anchor, delta_x, delta_y))

    return change_object(layout, item_id, move)


def rotate_item(layout: Layout, item_id: str, rotation: float) -> Layout:
    """Turn an object to an angle in degrees; one against a wall always faces away from it."""

    def turn(item: PlacedObject) -> PlacedObject:
        if isinstance(item.anchor, WallAnchor):
            raise ValueError(f"{item.id} stands against a wall and always faces away from it")
        return replace(item, anchor=turned(item.anchor, rotation))

    return change_object(layout, item_id, turn)


def shifted(item: Placed, delta_x: float, delta_y: float) -> Placed:
    """Return an item with an x, y position shifted by whole grid steps, like moving a wall."""

    delta_x, delta_y = round(delta_x / GRID_SIZE) * GRID_SIZE, round(delta_y / GRID_SIZE) * GRID_SIZE

    return replace(item, x=round(item.x + delta_x, 6), y=round(item.y + delta_y, 6))


def turned(item: Placed, rotation: float) -> Placed:
    """Return an item turned to an angle in degrees.

    Like drawing walls, the angle snaps to a multiple of 45 degrees when it's close to one;
    otherwise it's rounded to whole degrees. The result is kept between 0 and 360.
    """

    nearest = round(rotation / ANGLE_STEP) * ANGLE_STEP
    rotation = nearest if abs(rotation - nearest) <= ANGLE_TOLERANCE else round(rotation)

    return replace(item, rotation=rotation % 360)


def change_object(layout: Layout, item_id: str, change: Callable[[PlacedObject], PlacedObject]) -> Layout:
    """Return a layout where an object is swapped for its changed version."""

    if not any(item.id == item_id for item in layout.objects):
        raise ValueError(f"Unknown object {item_id}")

    return replace(layout, objects=[change(item) if item.id == item_id else item for item in layout.objects])


def find_opening(layout: Layout, opening_id: str) -> Opening:
    """Return the door or window with this id, or raise when it doesn't exist."""

    for opening in layout.openings:
        if opening.id == opening_id:
            return opening

    raise ValueError(f"Unknown door or window {opening_id}")


def replace_opening(layout: Layout, changed: Opening) -> Layout:
    """Return a layout where one door or window is swapped for its changed version."""

    return replace(layout, openings=[changed if item.id == changed.id else item for item in layout.openings])


def delete_item(layout: Layout, item_id: str) -> Layout:
    """Delete a node, wall, door, window or object by its id."""

    if item_id in layout.nodes:
        return delete_node(layout, item_id)

    if any(wall.id == item_id for wall in layout.walls):
        return delete_wall(layout, item_id)

    openings = [opening for opening in layout.openings if opening.id != item_id]
    objects = [item for item in layout.objects if item.id != item_id]
    if len(openings) == len(layout.openings) and len(objects) == len(layout.objects):
        raise ValueError(f"Unknown item {item_id}")

    return replace(layout, openings=openings, objects=objects)
