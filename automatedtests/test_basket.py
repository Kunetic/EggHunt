"""Tests for telling whether an egg is inside the basket."""

from egghunt.prefabs.basket import HEIGHT, INNER_SIZE, is_inside_basket
from egghunt.task.task_file import Basket


def test_point_inside_turned_basket_counts() -> None:
    basket = Basket(x=1.0, y=1.0, rotation=45)

    assert is_inside_basket((1.0, 1.0 + INNER_SIZE * 0.6, 0.05), basket)  # Into a corner of the turned basket.
    assert not is_inside_basket((1.0 + INNER_SIZE * 0.6, 1.0 + INNER_SIZE * 0.6, 0.05), basket)


def test_point_above_the_rim_does_not_count() -> None:
    assert not is_inside_basket((1.0, 1.0, HEIGHT + 0.05), Basket(x=1.0, y=1.0, rotation=0))
