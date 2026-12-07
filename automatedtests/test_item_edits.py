"""Tests for placing doors and windows and deleting items."""

from pathlib import Path

import pytest

from egghunt.layout.item_edits import add_opening, delete_item
from egghunt.layout.layout_file import check_layout, load_layout

TEST_ROOM = Path(__file__).parent.parent / "data" / "layouts" / "test_room.json"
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
