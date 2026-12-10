"""Builds a bookcase: an open-fronted box with shelves inside.

The bookcase stands on the floor around its origin, with its open front facing its own -y side.
The boards (bottom, shelves) split the inside into compartments, numbered from the bottom up; each is a slot
("slot_shelf_<n>") where things can be put. Its top is a slot too ("slot_top").
"""

import mujoco

from scene_toolkit.prefabs.slots import add_slot
from scene_toolkit.scene.shapes import add_box, surface
from scene_toolkit.scene.wall_geometry import Box

BOARD = 0.02  # Meters; thickness of every board.
SLOT_HEIGHT = 0.3  # Meters of room above the top that things put on it may use.
WOOD_COLOR = [0.62, 0.48, 0.33, 1.0]


def build_bookcase(size: list[float], shelves: int, material: str | None = None) -> mujoco.MjSpec:
    """Build a bookcase of a given width, depth and height in meters, with a number of shelves between its bottom
    and its top. A material, when given, covers all of it."""

    width, depth, height = size
    spec = mujoco.MjSpec()
    wood = surface(spec, material, WOOD_COLOR)
    body = spec.worldbody.add_body(name="bookcase")
    half_width, half_depth, half_board = width / 2, depth / 2, BOARD / 2
    inner_half_width = half_width - BOARD

    # Two sides, a back, a top and a bottom.
    for index, sign in enumerate([-1, 1]):
        side = Box((sign * (half_width - half_board), 0, height / 2), (half_board, half_depth, height / 2), 0.0)
        add_box(body, f"side_{index}", side, wood)
    back = Box((0, half_depth - half_board, height / 2), (inner_half_width, half_board, height / 2), 0.0)
    add_box(body, "back", back, wood)
    add_box(body, "top", Box((0, 0, height - half_board), (inner_half_width, half_depth, half_board), 0.0), wood)
    add_box(body, "bottom", Box((0, 0, half_board), (inner_half_width, half_depth, half_board), 0.0), wood)

    # The shelves split the inside evenly; each compartment above a board is a slot.
    inner_depth_half = half_depth - half_board
    compartment = (height - 2 * BOARD - shelves * BOARD) / (shelves + 1)
    for number in range(1, shelves + 2):
        floor = BOARD + (number - 1) * (compartment + BOARD)
        if number > 1:
            board = Box((0, -half_board, floor - half_board), (inner_half_width, inner_depth_half, half_board), 0.0)
            add_box(body, f"shelf_{number - 1}", board, wood)
        slot_half = (inner_half_width, inner_depth_half, compartment / 2)
        add_slot(body, f"shelf_{number}", (0, -half_board, floor + compartment / 2), slot_half)

    add_slot(body, "top", (0, 0, height + SLOT_HEIGHT / 2), (half_width, half_depth, SLOT_HEIGHT / 2))

    return spec
