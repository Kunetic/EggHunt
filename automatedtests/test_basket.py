"""Tests for telling whether an egg is inside the basket."""

import math

from egghunt.prefabs.basket import HEIGHT, INNER_SIZE, is_inside_basket
from scene_toolkit.prefabs.prefab_loader import PlacedPrefab


def basket_at(x: float, y: float, rotation: float) -> PlacedPrefab:
    return PlacedPrefab("basket", (x, y, 0.0), math.radians(rotation), {})


def test_point_inside_turned_basket_counts() -> None:
    basket = basket_at(1.0, 1.0, 45)

    assert is_inside_basket((1.0, 1.0 + INNER_SIZE * 0.6, 0.05), basket)  # Into a corner of the turned basket.
    assert not is_inside_basket((1.0 + INNER_SIZE * 0.6, 1.0 + INNER_SIZE * 0.6, 0.05), basket)


def test_point_above_the_rim_does_not_count() -> None:
    assert not is_inside_basket((1.0, 1.0, HEIGHT + 0.05), basket_at(1.0, 1.0, 0))
