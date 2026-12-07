"""Edits the things in a layout other than walls: doors, windows and furniture.

It also offers one delete that works for anything with an id, so the editor
doesn't need to know what kind of item is selected.
Every function returns a new layout; the old one is left unchanged.
"""

from dataclasses import replace

from egghunt.layout.layout_file import Layout
from egghunt.layout.wall_edits import delete_node, delete_wall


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
