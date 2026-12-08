"""Tests for reading and writing placed objects and their anchors, and for checking what they're anchored to."""

from dataclasses import replace
from pathlib import Path

import pytest

from scene_toolkit.layout.layout_file import check_layout, load_layout
from scene_toolkit.layout.placed_objects import (
    CeilingAnchor,
    FloorAnchor,
    FreeAnchor,
    ObjectAnchor,
    PlacedObject,
    WallAnchor,
    object_from_dict,
    object_to_dict,
)
from scene_toolkit.task.task_file import check_task, load_task

DATA = Path(__file__).parent / "data"


@pytest.mark.parametrize(
    "item",
    [
        PlacedObject("table1", "table", FloorAnchor(1.0, 2.0, 90), {"size": [1.0, 0.5, 0.7]}),
        PlacedObject("cabinet1", "cabinet", WallAnchor("w1", "right", 1.2, 0.01)),
        PlacedObject("shelf1", "table", WallAnchor("w1", "left", 1.0, 0.0, height=1.4)),
        PlacedObject("lamp1", "mug", CeilingAnchor(1.0, 2.0, 30, gap=0.2)),
        PlacedObject("ball1", "egg", FreeAnchor(1.0, 2.0, 1.5, 0)),
        PlacedObject("mug1", "mug", ObjectAnchor("table1", 0.1, -0.2, 45, slot="top")),
        PlacedObject("chair1", "table", ObjectAnchor("table1", 0.0, -0.8, 0)),
    ],
)
def test_objects_survive_a_round_trip_through_a_file(item: PlacedObject) -> None:
    assert object_from_dict(object_to_dict(item)) == item


def test_empty_settings_and_missing_slot_are_left_out_of_the_file() -> None:
    data = object_to_dict(PlacedObject("chair1", "table", ObjectAnchor("table1", 0.0, -0.8, 0)))

    assert "params" not in data and "slot" not in data["anchor"]


def test_wall_side_must_be_left_or_right() -> None:
    with pytest.raises(ValueError, match="'left' or 'right'"):
        object_from_dict({"id": "c", "prefab": "cabinet", "anchor": {"wall": "w1", "side": "up", "along": 1}})


def test_layout_refuses_objects_anchored_to_missing_things() -> None:
    layout = load_layout(DATA / "test_room" / "environment.json")
    on_missing_wall = PlacedObject("cabinet1", "cabinet", WallAnchor("w99", "left", 1.0))
    on_itself = PlacedObject("mug1", "mug", ObjectAnchor("mug1", 0, 0, 0))

    with pytest.raises(ValueError, match="unknown wall w99"):
        check_layout(replace(layout, objects=[*layout.objects, on_missing_wall]))
    with pytest.raises(ValueError, match="unknown object mug1"):
        check_layout(replace(layout, objects=[*layout.objects, on_itself]))


def test_task_objects_may_use_layout_objects_but_not_their_ids() -> None:
    task = load_task(DATA / "test_room" / "tasks" / "test_task.json")
    layout = load_layout(DATA / "test_room" / "environment.json")
    check_task(task, layout)  # The egg lies on the layout's table.

    clash = PlacedObject("table1", "egg", FloorAnchor(0, 0, 0))
    with pytest.raises(ValueError, match="already in use: \\['table1'\\]"):
        check_task(replace(task, objects=[*task.objects, clash]), layout)


def test_a_ceiling_anchor_is_marked_in_the_file() -> None:
    data = object_to_dict(PlacedObject("lamp1", "mug", CeilingAnchor(1.0, 2.0, 0)))

    assert data["anchor"]["ceiling"] is True
