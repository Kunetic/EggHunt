"""Tests for the box math the spawner uses: overlaps, touching, turned boxes and boxes inside others."""

import math

from scene_toolkit.placement.poses import Pose
from scene_toolkit.scene.wall_geometry import Box
from scene_toolkit.spawning.boxes import boxes_overlap, inside_box, placed_box

CUBE = Box((0.0, 0.0, 0.5), (0.5, 0.5, 0.5), 0.0)


def test_boxes_that_share_space_overlap() -> None:
    assert boxes_overlap(CUBE, Box((0.8, 0.0, 0.5), (0.5, 0.5, 0.5), 0.0))


def test_boxes_that_only_touch_do_not_overlap() -> None:
    assert not boxes_overlap(CUBE, Box((1.0, 0.0, 0.5), (0.5, 0.5, 0.5), 0.0))
    assert not boxes_overlap(CUBE, Box((0.0, 0.0, 1.5), (0.5, 0.5, 0.5), 0.0))  # Standing on top.


def test_a_margin_keeps_boxes_apart() -> None:
    assert boxes_overlap(CUBE, Box((1.05, 0.0, 0.5), (0.5, 0.5, 0.5), 0.0), margin=0.1)


def test_a_turned_box_reaches_further_along_its_diagonal() -> None:
    # Turned 45 degrees, the cube's corner reaches about 0.71 m from its middle.
    turned = Box((0.0, 0.0, 0.5), (0.5, 0.5, 0.5), math.pi / 4)

    assert boxes_overlap(turned, Box((1.15, 0.0, 0.5), (0.5, 0.5, 0.5), 0.0))
    assert not boxes_overlap(turned, Box((1.25, 0.0, 0.5), (0.5, 0.5, 0.5), 0.0))


def test_inside_box_allows_only_a_little_slack() -> None:
    small = Box((0.0, 0.0, 0.5), (0.2, 0.2, 0.2), 0.0)

    assert inside_box(small, CUBE, 0.0)
    assert not inside_box(Box((0.4, 0.0, 0.5), (0.2, 0.2, 0.2), 0.0), CUBE, 0.001)


def test_placed_box_moves_and_turns_with_its_object() -> None:
    part = Box((1.0, 0.0, 0.1), (0.1, 0.1, 0.1), 0.0)
    placed = placed_box(part, Pose(2.0, 3.0, 0.5, math.pi / 2))

    assert placed.center == (2.0 + math.cos(math.pi / 2), 4.0, 0.6)
    assert placed.yaw == math.pi / 2
