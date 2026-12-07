"""Edits the things in a layout other than walls: doors, windows and furniture.

It also offers one delete that works for anything with an id, so the editor
doesn't need to know what kind of item is selected.
Every function returns a new layout; the old one is left unchanged.
"""

from dataclasses import replace

from egghunt.layout.layout_file import Layout, Opening
from egghunt.layout.snapping import GRID_SIZE, find_nearest_wall
from egghunt.layout.wall_edits import delete_node, delete_wall

# Sizes of new doors and windows, in meters.
OPENING_DEFAULTS = {
    "door": {"width": 0.9, "height": 2.1, "sill": 0.0},
    "window": {"width": 1.2, "height": 1.0, "sill": 0.9},
}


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
        raise ValueError(f"Wall {wall.id} is too short for a {opening_type}")
    center = round(along / GRID_SIZE) * GRID_SIZE
    offset = min(max(center - size["width"] / 2, 0.0), length - size["width"])

    opening = Opening(id=layout.new_id(opening_type), type=opening_type, wall=wall.id, offset=round(offset, 6), **size)

    return replace(layout, openings=[*layout.openings, opening])


def delete_item(layout: Layout, item_id: str) -> Layout:
    """Delete a node, wall, door, window or piece of furniture by its id."""

    if item_id in layout.nodes:
        return delete_node(layout, item_id)

    if any(wall.id == item_id for wall in layout.walls):
        return delete_wall(layout, item_id)

    openings = [opening for opening in layout.openings if opening.id != item_id]
    furniture = [piece for piece in layout.furniture if piece.id != item_id]
    if len(openings) == len(layout.openings) and len(furniture) == len(layout.furniture):
        raise ValueError(f"Unknown item {item_id}")

    return replace(layout, openings=openings, furniture=furniture)
