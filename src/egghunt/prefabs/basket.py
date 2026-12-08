"""Builds the basket the robot drops the eggs into: an open box standing on the floor.

The basket is fixed in place for now. It's built from a bottom and four thin sides.
It also tells whether a point, like an egg's middle, lies inside the basket.
"""

import math

import mujoco

from scene_toolkit.prefabs.prefab_loader import PlacedPrefab
from scene_toolkit.scene.shapes import add_box
from scene_toolkit.scene.wall_geometry import Box

BASKET_PREFAB = "basket"  # The prefab a task uses for the basket.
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


def is_inside_basket(point: tuple[float, float, float], basket: PlacedPrefab) -> bool:
    """Tell whether a point lies inside a placed basket, below its rim."""

    # Turn the point into the basket's own directions.
    angle = basket.yaw
    delta_x, delta_y = point[0] - basket.position[0], point[1] - basket.position[1]
    local_x = delta_x * math.cos(angle) + delta_y * math.sin(angle)
    local_y = -delta_x * math.sin(angle) + delta_y * math.cos(angle)

    return max(abs(local_x), abs(local_y)) < INNER_SIZE / 2 and point[2] < HEIGHT
