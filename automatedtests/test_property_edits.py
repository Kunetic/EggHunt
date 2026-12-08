"""Tests for changing the properties of single items."""

from pathlib import Path

import pytest

from scene_toolkit.layout.layout_file import check_layout, load_layout
from scene_toolkit.layout.property_edits import set_properties

TEST_ROOM = Path(__file__).parent / "data" / "test_room.json"


@pytest.fixture
def layout():
    return load_layout(TEST_ROOM)


def test_window_height_and_sill_change(layout) -> None:
    new = set_properties(layout, "window1", {"height": "1.2", "sill": 0.5})

    window = new.openings[1]
    assert (window.height, window.sill) == (1.2, 0.5)
    check_layout(new)


def test_wall_thickness_changes(layout) -> None:
    new = set_properties(layout, "w1", {"thickness": 0.2})

    assert new.walls[0].thickness == 0.2


def test_node_moves_without_snapping(layout) -> None:
    new = set_properties(layout, "n3", {"x": 4.37, "y": 5.12})

    assert (new.nodes["n3"].x, new.nodes["n3"].y) == (4.37, 5.12)


def test_object_size_and_rotation_change(layout) -> None:
    new = set_properties(layout, "table1", {"depth": 1.0, "rotation": 45})

    table = new.objects[0]
    assert table.params["size"] == [1.2, 1.0, 0.75]
    assert table.anchor.rotation == 45


def test_object_on_a_floor_has_no_wall_fields(layout) -> None:
    with pytest.raises(ValueError, match="table1 has no field along"):
        set_properties(layout, "table1", {"along": 1.0})


def test_unknown_field_is_refused(layout) -> None:
    with pytest.raises(ValueError, match="has no field"):
        set_properties(layout, "w1", {"color": 1})


def test_size_of_zero_is_refused(layout) -> None:
    with pytest.raises(ValueError, match="more than 0"):
        set_properties(layout, "door1", {"width": 0})


def test_text_that_is_not_a_number_is_refused(layout) -> None:
    with pytest.raises(ValueError, match="must be a number"):
        set_properties(layout, "door1", {"width": "wide"})


def test_window_taller_than_its_wall_is_caught_by_the_layout_check(layout) -> None:
    new = set_properties(layout, "window1", {"height": 3.0})

    with pytest.raises(ValueError, match="too tall for its wall"):
        check_layout(new)
