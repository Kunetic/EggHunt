"""Tests for choosing from which side the robot reaches for an egg in a slot."""

import math

import numpy as np
import pytest

from egghunt.task.egg_reach import reach_direction

HALF_SIZE = np.array([0.6, 0.4, 0.15])  # A 1.2 by 0.8 m table top.


def turned(degrees: float) -> np.ndarray:
    angle = math.radians(degrees)
    return np.array([[math.cos(angle), -math.sin(angle), 0], [math.sin(angle), math.cos(angle), 0], [0, 0, 1]])


@pytest.mark.parametrize(
    ("point", "expected"),
    [
        ((0.0, -0.3, 0.8), (0.0, 1.0)),  # Near the -y edge: reach in along +y.
        ((0.0, 0.35, 0.8), (0.0, -1.0)),
        ((0.55, 0.0, 0.8), (-1.0, 0.0)),
        ((-0.5, 0.1, 0.8), (1.0, 0.0)),
    ],
)
def test_reach_comes_in_across_the_nearest_edge(point, expected) -> None:
    assert reach_direction(np.zeros(3), np.eye(3), HALF_SIZE, point) == pytest.approx(expected)


def test_reach_turns_with_the_slot() -> None:
    # The table is turned a quarter, so its -y edge now faces the world's +x.
    center = np.array([2.0, 3.0, 0.9])
    point = center + turned(90) @ np.array([0.0, -0.3, 0.0])

    assert reach_direction(center, turned(90), HALF_SIZE, tuple(point)) == pytest.approx((-1.0, 0.0), abs=1e-9)
