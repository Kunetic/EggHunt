"""Builds a chair: a seat on four legs, with a backrest along its back.

The chair stands on the floor around its origin, with its front facing its own -y side, so a chair turned to face
a table has its back away from it. The seat is a slot ("slot_seat") where things can be put.
"""

import mujoco

from scene_toolkit.prefabs.slots import add_slot
from scene_toolkit.scene.shapes import add_box, surface
from scene_toolkit.scene.wall_geometry import Box

SEAT_HEIGHT = 0.46  # Meters from the floor to the top of the seat.
SEAT_THICKNESS = 0.04
LEG_WIDTH = 0.04
BACK_THICKNESS = 0.03
SLOT_HEIGHT = 0.3  # Meters of room above the seat that things put on it may use.
WOOD_COLOR = [0.5, 0.34, 0.2, 1.0]


def build_chair(size: list[float], material: str | None = None) -> mujoco.MjSpec:
    """Build a chair of a given width, depth and height (the top of its backrest), in meters, in a material when
    one is given."""

    width, depth, height = size
    spec = mujoco.MjSpec()
    wood = surface(spec, material, WOOD_COLOR)
    body = spec.worldbody.add_body(name="chair")
    half_width, half_depth = width / 2, depth / 2

    # The seat, on a leg under each corner.
    seat = Box((0, 0, SEAT_HEIGHT - SEAT_THICKNESS / 2), (half_width, half_depth, SEAT_THICKNESS / 2), 0.0)
    add_box(body, "seat", seat, wood)
    leg_height = SEAT_HEIGHT - SEAT_THICKNESS
    corner_x, corner_y = half_width - LEG_WIDTH / 2, half_depth - LEG_WIDTH / 2
    for index, (sign_x, sign_y) in enumerate([(1, 1), (1, -1), (-1, 1), (-1, -1)]):
        leg = Box(
            (sign_x * corner_x, sign_y * corner_y, leg_height / 2), (LEG_WIDTH / 2, LEG_WIDTH / 2, leg_height / 2), 0.0
        )
        add_box(body, f"leg_{index}", leg, wood)

    # The backrest rises from the seat's back edge.
    back_height = height - SEAT_HEIGHT
    back = Box(
        (0, half_depth - BACK_THICKNESS / 2, SEAT_HEIGHT + back_height / 2),
        (half_width, BACK_THICKNESS / 2, back_height / 2),
        0.0,
    )
    add_box(body, "back", back, wood)

    # The seat in front of the backrest is where things can be put.
    slot_half = (half_width, half_depth - BACK_THICKNESS / 2, SLOT_HEIGHT / 2)
    add_slot(body, "seat", (0, -BACK_THICKNESS / 2, SEAT_HEIGHT + SLOT_HEIGHT / 2), slot_half)

    return spec
