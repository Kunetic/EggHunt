"""Math on upright boxes turned around the vertical axis: moving them with an object, and checking overlaps.

Boxes are scene_toolkit.scene.wall_geometry.Box: a center, half sizes and a yaw in radians.
Boxes that only touch, like a mug standing on a table's top, don't overlap.
"""

import math

import numpy as np

from scene_toolkit.placement.poses import Pose
from scene_toolkit.scene.wall_geometry import Box

TOUCH = 1e-6  # Meters two boxes may share before they count as overlapping, for boxes that merely touch.


def placed_box(box: Box, pose: Pose) -> Box:
    """Return a box given in an object's own frame where it ends up when the object stands at a pose."""

    cos, sin = math.cos(pose.yaw), math.sin(pose.yaw)
    x, y, z = box.center
    center = (pose.x + x * cos - y * sin, pose.y + x * sin + y * cos, pose.z + z)

    return Box(center, box.half_size, box.yaw + pose.yaw)


def boxes_overlap(first: Box, second: Box, margin: float = 0.0) -> bool:
    """Tell whether two boxes overlap, with the first one grown sideways by a margin all around."""

    if abs(first.center[2] - second.center[2]) >= first.half_size[2] + second.half_size[2] - TOUCH:
        return False

    # Two turned rectangles overlap unless some edge direction of either one separates them.
    grown = (first.half_size[0] + margin, first.half_size[1] + margin)
    between = np.subtract(second.center[:2], first.center[:2])
    axes = [*rectangle_axes(first.yaw), *rectangle_axes(second.yaw)]
    for axis in axes:
        reach = rectangle_reach(grown, first.yaw, axis) + rectangle_reach(second.half_size[:2], second.yaw, axis)
        if abs(between @ axis) >= reach - TOUCH:
            return False

    return True


def inside_box(inner: Box, outer: Box, slack: float) -> bool:
    """Tell whether a box lies inside another one, allowing it to stick out by a little slack."""

    cos, sin = math.cos(-outer.yaw), math.sin(-outer.yaw)
    for corner in box_corners(inner):
        x, y = corner[0] - outer.center[0], corner[1] - outer.center[1]
        local = (x * cos - y * sin, x * sin + y * cos, corner[2] - outer.center[2])
        if any(abs(value) > half + slack for value, half in zip(local, outer.half_size, strict=True)):
            return False

    return True


def box_corners(box: Box) -> list[tuple[float, float, float]]:
    """Return a box's eight corners."""

    cos, sin = math.cos(box.yaw), math.sin(box.yaw)
    corners = []
    for sign_x in (-1, 1):
        for sign_y in (-1, 1):
            x, y = sign_x * box.half_size[0], sign_y * box.half_size[1]
            for sign_z in (-1, 1):
                corners.append(
                    (
                        box.center[0] + x * cos - y * sin,
                        box.center[1] + x * sin + y * cos,
                        box.center[2] + sign_z * box.half_size[2],
                    )
                )

    return corners


def rectangle_axes(yaw: float) -> list[np.ndarray]:
    """Return the two edge directions of a rectangle turned by a yaw."""

    return [np.array([math.cos(yaw), math.sin(yaw)]), np.array([-math.sin(yaw), math.cos(yaw)])]


def rectangle_reach(half_size: tuple[float, float], yaw: float, axis: np.ndarray) -> float:
    """Return how far a turned rectangle reaches from its middle along a direction."""

    width_axis, depth_axis = rectangle_axes(yaw)

    return half_size[0] * abs(width_axis @ axis) + half_size[1] * abs(depth_axis @ axis)
