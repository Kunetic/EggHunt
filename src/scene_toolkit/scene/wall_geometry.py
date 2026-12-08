"""Cuts a straight wall into solid boxes around its holes.

A physics engine can't cut a hole in a box, so a wall with a door or window
is built from several boxes: pieces beside each hole, below it and above it.
This module only does the math; it knows nothing about layouts or MuJoCo.
"""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Box:
    """A box standing upright, turned around the vertical axis.

    Yaw is in radians.
    """

    center: tuple[float, float, float]
    half_size: tuple[float, float, float]
    yaw: float


@dataclass(frozen=True)
class Gap:
    """A rectangular hole in a wall.

    Start and end are distances along the wall, measured from the wall's start point.
    Bottom and top are heights above the floor.
    """

    start: float
    end: float
    bottom: float
    top: float


def calculate_wall_boxes(
    start: tuple[float, float],
    end: tuple[float, float],
    thickness: float,
    height: float,
    gaps: list[Gap],
) -> list[Box]:
    """Return the solid boxes that make up a wall with the given holes.

    Gaps must lie inside the wall and must not overlap.
    """

    # Work out the wall's direction and length.
    delta_x, delta_y = end[0] - start[0], end[1] - start[1]
    length = math.hypot(delta_x, delta_y)
    yaw = math.atan2(delta_y, delta_x)

    # Describe each solid piece as a rectangle on the wall's face: (left, right, bottom, top).
    pieces = []
    left = 0.0
    for gap in sorted(gaps, key=lambda gap: gap.start):
        pieces.append((left, gap.start, 0.0, height))
        pieces.append((gap.start, gap.end, 0.0, gap.bottom))
        pieces.append((gap.start, gap.end, gap.top, height))
        left = gap.end
    pieces.append((left, length, 0.0, height))

    # Turn every piece with a real size into a box placed in the world.
    boxes = []
    for left, right, bottom, top in pieces:
        if right - left > 0 and top - bottom > 0:
            boxes.append(place_piece(start, yaw, thickness, left, right, bottom, top))

    return boxes


def place_piece(
    start: tuple[float, float],
    yaw: float,
    thickness: float,
    left: float,
    right: float,
    bottom: float,
    top: float,
) -> Box:
    """Turn a rectangle on a wall's face into a box in the world."""

    # The box center lies halfway along the piece, measured from the wall's start point.
    along = (left + right) / 2
    center = (
        start[0] + along * math.cos(yaw),
        start[1] + along * math.sin(yaw),
        (bottom + top) / 2,
    )
    half_size = ((right - left) / 2, thickness / 2, (top - bottom) / 2)

    return Box(center=center, half_size=half_size, yaw=yaw)
