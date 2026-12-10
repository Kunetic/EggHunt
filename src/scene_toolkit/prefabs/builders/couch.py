"""Builds a couch: a base with a seat cushion, a backrest along its back and an arm at each end.

The couch stands on the floor around its origin, with its front facing its own -y side, so a wall anchor puts
its back against the wall. The seat between the arms is a slot ("slot_seat") where things can be put.
"""

import mujoco

from scene_toolkit.prefabs.slots import add_slot
from scene_toolkit.scene.shapes import add_box, surface
from scene_toolkit.scene.wall_geometry import Box

SEAT_HEIGHT = 0.44  # Meters from the floor to the top of the cushion.
CUSHION = 0.12  # Meters; the cushion's thickness, on top of the base.
BACK_DEPTH = 0.2  # Meters; how deep the backrest is.
ARM_WIDTH = 0.16
ARM_HEIGHT = 0.62
SLOT_HEIGHT = 0.3  # Meters of room above the seat that things put on it may use.
FABRIC_COLOR = [0.35, 0.42, 0.52, 1.0]
CUSHION_COLOR = [0.42, 0.5, 0.6, 1.0]


def build_couch(size: list[float], material: str | None = None) -> mujoco.MjSpec:
    """Build a couch of a given width, depth and height (the top of its backrest), in meters, covered in a
    material when one is given."""

    width, depth, height = size
    spec = mujoco.MjSpec()
    fabric = surface(spec, material, FABRIC_COLOR)
    cushion = surface(spec, material, CUSHION_COLOR)
    body = spec.worldbody.add_body(name="couch")
    half_width, half_depth = width / 2, depth / 2

    # The base, the backrest along the back, and an arm at each end.
    base_height = SEAT_HEIGHT - CUSHION
    add_box(body, "base", Box((0, 0, base_height / 2), (half_width, half_depth, base_height / 2), 0.0), fabric)
    back = Box((0, half_depth - BACK_DEPTH / 2, height / 2), (half_width, BACK_DEPTH / 2, height / 2), 0.0)
    add_box(body, "back", back, fabric)
    for index, sign in enumerate([-1, 1]):
        arm = Box(
            (sign * (half_width - ARM_WIDTH / 2), 0, ARM_HEIGHT / 2), (ARM_WIDTH / 2, half_depth, ARM_HEIGHT / 2), 0.0
        )
        add_box(body, f"arm_{index}", arm, fabric)

    # The cushion fills the seat between the arms, in front of the backrest.
    seat_half = (half_width - ARM_WIDTH, (depth - BACK_DEPTH) / 2, CUSHION / 2)
    seat_y = -BACK_DEPTH / 2
    add_box(body, "cushion", Box((0, seat_y, SEAT_HEIGHT - CUSHION / 2), seat_half, 0.0), cushion)
    add_slot(body, "seat", (0, seat_y, SEAT_HEIGHT + SLOT_HEIGHT / 2), (seat_half[0], seat_half[1], SLOT_HEIGHT / 2))

    return spec
