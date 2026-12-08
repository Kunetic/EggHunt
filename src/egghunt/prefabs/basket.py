"""Builds a basket: an open box standing on the floor, built from a bottom and four thin sides.

It's just something to place in a room; the robot collects the eggs in its own basket (see robot_basket).
"""

import math

import mujoco

from scene_toolkit.scene.shapes import add_box
from scene_toolkit.scene.wall_geometry import Box

INNER_SIZE = 0.30  # Meters across the inside, both ways.
HEIGHT = 0.15  # Meters from the floor to the rim.
SIDE_THICKNESS = 0.01
BASKET_COLOR = [0.76, 0.6, 0.38, 1.0]  # Wicker.


def build_basket() -> mujoco.MjSpec:
    """Build the basket, standing on the floor around its origin."""

    spec = mujoco.MjSpec()
    body = spec.worldbody.add_body(name="basket")

    # The bottom, and one side along each edge.
    half_inner, half_side = INNER_SIZE / 2, SIDE_THICKNESS / 2
    add_box(body, "bottom", Box((0, 0, half_side), (half_inner, half_inner, half_side), 0.0), BASKET_COLOR)
    for index, yaw in enumerate([0, math.pi / 2, math.pi, -math.pi / 2]):
        offset = half_inner + half_side
        center = (offset * math.cos(yaw), offset * math.sin(yaw), HEIGHT / 2)
        side = Box(center, (half_side, half_inner + SIDE_THICKNESS, HEIGHT / 2), yaw)
        add_box(body, f"side_{index}", side, BASKET_COLOR)

    return spec
