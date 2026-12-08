"""Tests for snapping points to nodes, walls, the grid and straight angles."""

from pathlib import Path

import pytest

from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.layout.snapping import snap_angle, snap_point

TEST_ROOM = Path(__file__).parent / "data" / "test_room" / "environment.json"
RADIUS = 0.15


@pytest.fixture
def layout():
    return load_layout(TEST_ROOM)


def test_point_near_a_node_snaps_to_it(layout) -> None:
    snap = snap_point(layout, 4.05, 0.08, RADIUS)

    assert snap.node == "n2"
    assert (snap.x, snap.y) == (4.0, 0.0)


def test_point_near_a_wall_middle_snaps_to_the_middle(layout) -> None:
    snap = snap_point(layout, 2.1, 0.05, RADIUS)

    assert snap.wall == "w1"
    assert (snap.x, snap.y) == pytest.approx((2.0, 0.0))


def test_point_along_a_wall_snaps_to_grid_steps_on_the_wall(layout) -> None:
    snap = snap_point(layout, 0.73, 0.06, RADIUS)

    assert snap.wall == "w1"
    assert (snap.x, snap.y) == pytest.approx((0.7, 0.0))


def test_point_in_open_space_snaps_to_the_grid(layout) -> None:
    snap = snap_point(layout, 1.234, 2.468, RADIUS)

    assert snap.node is None and snap.wall is None
    assert (snap.x, snap.y) == (1.2, 2.5)


def test_ignored_node_and_its_walls_are_skipped(layout) -> None:
    snap = snap_point(layout, 4.05, 0.08, RADIUS, ignore_nodes=frozenset({"n2"}))

    assert snap.node is None and snap.wall is None


def test_almost_straight_line_is_straightened() -> None:
    assert snap_angle((0, 0), 2.0, 0.1) == pytest.approx((2.0025, 0.0), abs=1e-3)


def test_clearly_diagonal_line_is_left_alone() -> None:
    assert snap_angle((0, 0), 2.0, 0.6) == (2.0, 0.6)
