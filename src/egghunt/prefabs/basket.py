"""Builds the basket the robot drops the eggs into: an open box standing on the floor.

The basket is fixed in place for now. It's built from a bottom and four thin sides.
"""

import math

import mujoco

from egghunt.task.task_file import Basket
from scene_toolkit.scene.scene_builder import add_box, yaw_to_quat
from scene_toolkit.scene.wall_geometry import Box

BASKET_ID = "basket"
INNER_SIZE = 0.30  # Meters across the inside, both ways.
HEIGHT = 0.15  # Meters from the floor to the rim.
SIDE_THICKNESS = 0.01
BASKET_COLOR = [0.76, 0.6, 0.38, 1.0]  # Wicker.


def add_basket(scene: mujoco.MjSpec, basket: Basket) -> None:
    """Add the basket at its spot on the floor."""

    body = scene.worldbody.add_body(
        name=BASKET_ID, pos=[basket.x, basket.y, 0], quat=yaw_to_quat(math.radians(basket.rotation))
    )

    # The bottom, and one side along each edge.
    half_inner, half_side = INNER_SIZE / 2, SIDE_THICKNESS / 2
    add_box(body, f"{BASKET_ID}_bottom", Box((0, 0, half_side), (half_inner, half_inner, half_side), 0.0), BASKET_COLOR)
    for index, yaw in enumerate([0, math.pi / 2, math.pi, -math.pi / 2]):
        offset = half_inner + half_side
        center = (offset * math.cos(yaw), offset * math.sin(yaw), HEIGHT / 2)
        side = Box(center, (half_side, half_inner + SIDE_THICKNESS, HEIGHT / 2), yaw)
        add_box(body, f"{BASKET_ID}_side_{index}", side, BASKET_COLOR)


def is_inside_basket(point: tuple[float, float, float], basket: Basket) -> bool:
    """Tell whether a point lies inside the basket, below its rim."""

    # Turn the point into the basket's own directions.
    angle = math.radians(basket.rotation)
    delta_x, delta_y = point[0] - basket.x, point[1] - basket.y
    local_x = delta_x * math.cos(angle) + delta_y * math.sin(angle)
    local_y = -delta_x * math.sin(angle) + delta_y * math.cos(angle)

    return max(abs(local_x), abs(local_y)) < INNER_SIZE / 2 and point[2] < HEIGHT
