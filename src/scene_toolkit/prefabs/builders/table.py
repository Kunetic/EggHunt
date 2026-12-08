"""Builds a table: a top on four legs, with room underneath to hide things.

The table stands on the floor around its origin. Its top is a slot ("slot_top")
where things can be put.
"""

import mujoco

from scene_toolkit.prefabs.slots import SLOT_COLOR, SLOT_GROUP
from scene_toolkit.scene.shapes import add_box
from scene_toolkit.scene.wall_geometry import Box

TOP_THICKNESS = 0.04
LEG_WIDTH = 0.05
SLOT_HEIGHT = 0.3  # Meters of room above the top that things put on it may use.
WOOD_COLOR = [0.55, 0.38, 0.22, 1.0]


def build_table(size: list[float]) -> mujoco.MjSpec:
    """Build a table of a given width, depth and height, in meters."""

    width, depth, height = size
    spec = mujoco.MjSpec()
    body = spec.worldbody.add_body(name="table")

    # The top sits at the full table height.
    top_half = (width / 2, depth / 2, TOP_THICKNESS / 2)
    add_box(body, "top", Box((0, 0, height - TOP_THICKNESS / 2), top_half, 0.0), WOOD_COLOR)

    # One leg under each corner of the top.
    leg_height = height - TOP_THICKNESS
    leg_half = (LEG_WIDTH / 2, LEG_WIDTH / 2, leg_height / 2)
    corner_x, corner_y = width / 2 - LEG_WIDTH / 2, depth / 2 - LEG_WIDTH / 2
    for index, (sign_x, sign_y) in enumerate([(1, 1), (1, -1), (-1, 1), (-1, -1)]):
        leg = Box((sign_x * corner_x, sign_y * corner_y, leg_height / 2), leg_half, 0.0)
        add_box(body, f"leg_{index}", leg, WOOD_COLOR)

    # The space above the top is where things can be put.
    body.add_site(
        name="slot_top",
        type=mujoco.mjtGeom.mjGEOM_BOX,
        pos=[0, 0, height + SLOT_HEIGHT / 2],
        size=[width / 2, depth / 2, SLOT_HEIGHT / 2],
        group=SLOT_GROUP,
        rgba=SLOT_COLOR,
    )

    return spec
