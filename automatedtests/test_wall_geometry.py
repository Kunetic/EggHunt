"""Tests for cutting walls into boxes around doors and windows."""

import math

import pytest

from scene_toolkit.scene.wall_geometry import Box, Gap, calculate_wall_boxes

THICKNESS = 0.1
HEIGHT = 2.5


def total_volume(boxes: list[Box]) -> float:
    """Add up the volume of all boxes."""

    return sum(8 * box.half_size[0] * box.half_size[1] * box.half_size[2] for box in boxes)


def test_wall_without_gaps_is_one_box() -> None:
    boxes = calculate_wall_boxes((0, 0), (4, 0), THICKNESS, HEIGHT, [])

    assert len(boxes) == 1
    assert boxes[0].center == pytest.approx((2, 0, HEIGHT / 2))
    assert boxes[0].half_size == pytest.approx((2, THICKNESS / 2, HEIGHT / 2))


def test_door_leaves_two_sides_and_a_piece_above() -> None:
    door = Gap(start=1.0, end=2.0, bottom=0.0, top=2.1)
    boxes = calculate_wall_boxes((0, 0), (4, 0), THICKNESS, HEIGHT, [door])

    # Left side, right side and the piece above the door; nothing below it.
    assert len(boxes) == 3
    assert total_volume(boxes) == pytest.approx(THICKNESS * (4 * HEIGHT - 1.0 * 2.1))


def test_window_leaves_pieces_on_all_four_sides() -> None:
    window = Gap(start=1.0, end=2.0, bottom=0.9, top=1.9)
    boxes = calculate_wall_boxes((0, 0), (4, 0), THICKNESS, HEIGHT, [window])

    assert len(boxes) == 4
    assert total_volume(boxes) == pytest.approx(THICKNESS * (4 * HEIGHT - 1.0 * 1.0))


def test_gap_at_wall_start_leaves_no_empty_piece() -> None:
    door = Gap(start=0.0, end=1.0, bottom=0.0, top=2.1)
    boxes = calculate_wall_boxes((0, 0), (4, 0), THICKNESS, HEIGHT, [door])

    assert len(boxes) == 2


def test_turned_wall_places_boxes_along_its_direction() -> None:
    boxes = calculate_wall_boxes((1, 1), (1, 5), THICKNESS, HEIGHT, [])

    assert boxes[0].center == pytest.approx((1, 3, HEIGHT / 2))
    assert boxes[0].yaw == pytest.approx(math.pi / 2)
