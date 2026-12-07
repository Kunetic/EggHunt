"""Tests for placing doors and windows and deleting items."""

from pathlib import Path

import pytest

from egghunt.layout.item_edits import add_opening, delete_item, move_item, move_opening, resize_opening, rotate_item
from egghunt.layout.layout_file import check_layout, load_layout

TEST_ROOM = Path(__file__).parent / "data" / "test_room.json"
RADIUS = 0.15


@pytest.fixture
def layout():
    return load_layout(TEST_ROOM)


def test_door_is_centered_on_the_click(layout) -> None:
    # The north wall w3 runs from (4, 5) to (0, 5), so x = 2.03 is about 2 meters along it.
    new = add_opening(layout, "door", 2.03, 5.04, RADIUS)

    door = new.openings[-1]
    assert (door.id, door.type, door.wall) == ("door2", "door", "w3")
    assert door.offset == pytest.approx(2.0 - 0.45)
    check_layout(new)


def test_window_near_a_wall_end_slides_inside_the_wall(layout) -> None:
    new = add_opening(layout, "window", 0.02, 4.9, RADIUS)

    window = new.openings[-1]
    assert window.wall == "w4"
    assert window.offset == pytest.approx(0.0)
    check_layout(new)


def test_click_away_from_walls_is_refused(layout) -> None:
    with pytest.raises(ValueError, match="Click on a wall"):
        add_opening(layout, "door", 2.0, 2.0, RADIUS)


def test_overlapping_opening_is_caught_by_the_layout_check(layout) -> None:
    new = add_opening(layout, "door", 1.0, 0.0, RADIUS)

    with pytest.raises(ValueError, match="overlap"):
        check_layout(new)


def test_deleting_a_door_keeps_its_wall(layout) -> None:
    new = delete_item(layout, "door1")

    assert [opening.id for opening in new.openings] == ["window1"]
    assert len(new.walls) == 4


def test_moving_a_door_keeps_its_width_and_stays_inside_the_wall(layout) -> None:
    new = move_opening(layout, "door1", 1.23)
    door = new.openings[0]
    assert (door.offset, door.width) == pytest.approx((1.2, 0.9))

    # Pushed past the wall's end, it stops at the end.
    new = move_opening(layout, "door1", 10.0)
    assert new.openings[0].offset == pytest.approx(4.0 - 0.9)


def test_resizing_a_door_sets_both_ends_on_the_grid(layout) -> None:
    new = resize_opening(layout, "door1", 0.48, 1.62)
    door = new.openings[0]

    assert (door.offset, door.width) == pytest.approx((0.5, 1.1))
    check_layout(new)


def test_resizing_works_with_ends_swapped(layout) -> None:
    new = resize_opening(layout, "door1", 1.6, 0.5)

    assert (new.openings[0].offset, new.openings[0].width) == pytest.approx((0.5, 1.1))


def test_resizing_below_the_minimum_width_is_refused(layout) -> None:
    with pytest.raises(ValueError, match="at least"):
        resize_opening(layout, "door1", 0.5, 0.6)


def test_table_moves_by_whole_grid_steps(layout) -> None:
    new = move_item(layout, "table1", 0.48, -1.02)

    table = new.furniture[0]
    assert (table.x, table.y, table.rotation) == (pytest.approx(2.5), pytest.approx(2.5), 0)
    assert layout.furniture[0].x == 2.0


def test_robot_start_moves_and_keeps_its_rotation(layout) -> None:
    new = move_item(layout, "robot", 1.0, 0.5)

    assert (new.robot_start.x, new.robot_start.y, new.robot_start.rotation) == (2.5, 2.0, 90)


def test_moving_an_unknown_item_is_refused(layout) -> None:
    with pytest.raises(ValueError, match="Unknown furniture"):
        move_item(layout, "w1", 1.0, 0.0)


def test_rotation_close_to_45_degrees_snaps_to_it(layout) -> None:
    new = rotate_item(layout, "table1", 48.7)

    assert new.furniture[0].rotation == 45


def test_rotation_away_from_45_degrees_is_rounded(layout) -> None:
    new = rotate_item(layout, "table1", 31.6)

    assert new.furniture[0].rotation == 32


def test_rotation_is_kept_between_0_and_360(layout) -> None:
    assert rotate_item(layout, "robot", -90.2).robot_start.rotation == 270
    assert rotate_item(layout, "robot", 358).robot_start.rotation == 0


def test_rotating_an_unknown_item_is_refused(layout) -> None:
    with pytest.raises(ValueError, match="Unknown furniture"):
        rotate_item(layout, "door1", 10)
