"""Tests for editing volumes in the editor: making, moving, turning, resizing, reattaching, deleting and reseeding."""

from dataclasses import replace
from pathlib import Path

import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.editor.editor_session import Document
from scene_toolkit.editor.object_edits import LAYOUT_PART, TASK_PART, Stage, delete_object
from scene_toolkit.editor.volume_edits import (
    add_volume,
    delete_volume,
    describe_volumes,
    fill_slot,
    find_volume,
    keep_volume_anchors,
    move_volume,
    reseed,
    resize_volume,
    rotate_volume,
    set_volume_anchor,
    set_volume_properties,
    slot_size,
)
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.layout.placed_objects import (
    CeilingAnchor,
    FloorAnchor,
    FreeAnchor,
    ObjectAnchor,
    PlacedObject,
    WallAnchor,
)
from scene_toolkit.task.task_file import load_task

DATA = Path(__file__).parent / "data" / "test_room"


@pytest.fixture(scope="module")
def catalog():
    return egghunt_catalog()


@pytest.fixture
def stage() -> Stage:
    """The test room with its table, and the test task with a basket and an egg on the table."""

    return Stage(load_layout(DATA / "environment.json"), load_task(DATA / "tasks" / "test_task.json"))


def test_a_volume_dragged_on_the_floor_stands_between_its_corners(stage, catalog) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.1), LAYOUT_PART)
    volume = find_volume(stage, volume_id)

    assert volume_id == "volume1"
    assert volume.anchor == FloorAnchor(1.0, 0.8, 0)
    assert volume.size == (1.0, 0.6, 0.5)
    assert volume in stage.layout.volumes


def test_a_volume_too_small_to_hold_anything_is_refused(stage, catalog) -> None:
    with pytest.raises(ValueError, match="at least one grid step"):
        add_volume(stage, catalog, (0.5, 0.5), (0.5, 1.5), LAYOUT_PART)


def test_filling_a_slot_makes_a_volume_of_the_slots_size(stage, catalog) -> None:
    stage, volume_id = fill_slot(stage, catalog, "table1", "top", TASK_PART)
    volume = find_volume(stage, volume_id)

    assert volume.anchor == ObjectAnchor("table1", 0.0, 0.0, 0, "top")
    assert volume.fits_slot
    assert volume in stage.task.volumes


def test_a_volume_filling_a_slot_moves_into_another_slot_and_takes_its_size(stage, catalog) -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", FloorAnchor(1.0, 4.0, 0))
    stage = replace(stage, layout=replace(stage.layout, objects=[*stage.layout.objects, cabinet]))
    stage, volume_id = fill_slot(stage, catalog, "cabinet1", "top", TASK_PART)

    stage = set_volume_properties(stage, catalog, volume_id, {"slot": "drawer_1"})

    volume = find_volume(stage, volume_id)
    assert volume.anchor == ObjectAnchor("cabinet1", 0.0, 0.0, 0, "drawer_1")
    assert volume.fits_slot
    assert slot_size(stage, catalog, volume) == pytest.approx((0.738, 0.391, 0.252))


def test_a_volume_cant_go_in_a_slot_its_object_lacks(stage, catalog) -> None:
    stage, volume_id = fill_slot(stage, catalog, "table1", "top", TASK_PART)

    with pytest.raises(ValueError, match="no slot drawer_1"):
        set_volume_properties(stage, catalog, volume_id, {"slot": "drawer_1"})


def test_the_environment_cant_fill_a_tasks_objects(stage, catalog) -> None:
    with pytest.raises(ValueError, match="environment's objects"):
        fill_slot(stage, catalog, "basket", "top", LAYOUT_PART)


def test_moving_a_floor_volume_shifts_it_by_grid_steps(stage, catalog) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.5), LAYOUT_PART)
    stage = move_volume(stage, catalog, volume_id, (0.52, -0.18))

    assert find_volume(stage, volume_id).anchor == FloorAnchor(1.5, 0.8, 0)


def test_a_volume_against_a_wall_slides_along_it(stage, catalog) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.5), LAYOUT_PART)
    stage = set_volume_anchor(stage, catalog, volume_id, "wall")
    along = find_volume(stage, volume_id).anchor.along
    stage = move_volume(stage, catalog, volume_id, (0.5, 0.5))  # Whichever wall it's on, it slides half a meter.
    anchor = find_volume(stage, volume_id).anchor

    assert isinstance(anchor, WallAnchor)
    assert abs(anchor.along - along) == pytest.approx(0.5)


def test_a_volume_that_fills_its_slot_moves_only_with_its_object(stage, catalog) -> None:
    stage, volume_id = fill_slot(stage, catalog, "table1", "top", TASK_PART)

    with pytest.raises(ValueError, match="fills its slot"):
        move_volume(stage, catalog, volume_id, (0.5, 0.0))


def test_volumes_turn_like_objects(stage, catalog) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.5), LAYOUT_PART)
    stage = rotate_volume(stage, volume_id, 47)

    assert find_volume(stage, volume_id).anchor.rotation == 45


def test_properties_change_the_size_and_the_rules(stage, catalog) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.5), LAYOUT_PART)
    values = {
        "height": "0.8",
        "prefabs": '{"egg": 1, "mug": 3}',
        "count": "[2, 4]",
        "spacing": "0.1",
        "random_turn": "false",
        "x": "1.2",
    }
    volume = find_volume(set_volume_properties(stage, catalog, volume_id, values), volume_id)

    assert volume.size == (1.0, 1.0, 0.8)
    assert volume.prefabs == {"egg": 1.0, "mug": 3.0}
    assert volume.count == (2, 4)
    assert (volume.gap, volume.random_turn) == (0.1, False)
    assert volume.anchor.x == 1.2


def test_resizing_a_slot_volume_starts_from_the_slots_size(stage, catalog) -> None:
    stage, volume_id = fill_slot(stage, catalog, "table1", "top", TASK_PART)
    volume = find_volume(set_volume_properties(stage, catalog, volume_id, {"width": "0.5"}), volume_id)

    assert volume.size[0] == 0.5
    assert volume.size[1] > 0.5  # The table's top is deeper than that.


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        ({"prefabs": '{"unicorn": 1}'}, "Unknown prefabs"),
        ({"prefabs": "{egg}"}, "valid JSON"),
        ({"count": "[3, 1]"}, "count"),
        ({"count": "3"}, "like \\[1, 3\\]"),
        ({"width": "0"}, "more than 0"),
        ({"along": "1"}, "no field"),
    ],
)
def test_properties_that_make_no_sense_are_refused(stage, catalog, values, reason) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.5), LAYOUT_PART)

    with pytest.raises(ValueError, match=reason):
        set_volume_properties(stage, catalog, volume_id, values)


@pytest.mark.parametrize(("kind", "anchor_type"), [("ceiling", CeilingAnchor), ("free", FreeAnchor)])
def test_a_volume_can_be_attached_to_other_things(stage, catalog, kind, anchor_type) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.5), LAYOUT_PART)
    anchor = find_volume(set_volume_anchor(stage, catalog, volume_id, kind), volume_id).anchor

    assert isinstance(anchor, anchor_type)
    assert (anchor.x, anchor.y) == (1.0, 1.0)


def test_a_volume_over_the_table_can_go_on_it(stage, catalog) -> None:
    stage, volume_id = add_volume(stage, catalog, (1.8, 3.3), (2.2, 3.7), TASK_PART)
    anchor = find_volume(set_volume_anchor(stage, catalog, volume_id, "object"), volume_id).anchor

    assert (anchor.object, anchor.slot) == ("table1", "top")


def test_deleting_a_volume_removes_it(stage, catalog) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.5), LAYOUT_PART)

    assert delete_volume(stage, volume_id).layout.volumes == []


def test_reseeding_changes_only_the_active_layers_seed(stage) -> None:
    reseeded = reseed(stage, TASK_PART)

    assert reseeded.layout.seed == stage.layout.seed
    assert reseeded.task.seed != stage.task.seed  # One chance in two billion of picking the same seed.


def test_a_volume_whose_object_is_deleted_stays_where_it_was_on_the_floor(stage, catalog) -> None:
    stage, _ = fill_slot(stage, catalog, "table1", "top", LAYOUT_PART)
    before = Document(stage.layout, {"hunt": stage.task})
    without_table = delete_object(stage, "table1")
    after = Document(without_table.layout, {"hunt": without_table.task})

    kept = keep_volume_anchors(before, after, catalog)
    volume = kept.layout.volumes[0]

    assert volume.anchor == FloorAnchor(2.0, 3.5, 0)
    assert volume.size[0] == pytest.approx(1.2, abs=0.1)


def test_described_volumes_show_their_outline_and_what_they_spawned(stage, catalog) -> None:
    stage, volume_id = fill_slot(stage, catalog, "table1", "top", TASK_PART)
    stage = replace(stage, task=replace(stage.task, volumes=[replace(stage.task.volumes[0], count=(2, 2))]))
    described = describe_volumes(stage, catalog)
    volume = described["volumes"][0]

    assert volume["id"] == volume_id
    assert (volume["part"], volume["anchor_kind"], volume["size"]) == ("task", "object", None)
    assert len(volume["outline"]) == 4
    assert volume["tie"] == [2.0, 3.5] or volume["tie"] == (2.0, 3.5)
    assert [item["volume"] for item in described["spawned"]] == [volume_id, volume_id]
    assert described["seeds"] == {"layout": 0, "task": 0}


def test_a_wall_volumes_bottom_and_height_are_set_apart(stage, catalog) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.5), LAYOUT_PART)
    stage = set_volume_anchor(stage, catalog, volume_id, "wall")
    volume = find_volume(
        set_volume_properties(stage, catalog, volume_id, {"bottom": "1.2", "height": "0.4"}), volume_id
    )

    assert volume.anchor.height == 1.2
    assert volume.size[2] == 0.4


def test_dragging_a_corner_resizes_and_keeps_the_opposite_corner(stage, catalog) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.5), LAYOUT_PART)
    stage = resize_volume(stage, catalog, volume_id, 1, (2.03, 0.18))  # Bottom right, out and down.
    volume = find_volume(stage, volume_id)

    assert volume.size == (1.5, 1.3, 0.5)
    assert volume.anchor == FloorAnchor(1.25, 0.85, 0)  # Its top-left corner stays at (0.5, 1.5).


def test_resizing_a_slot_volume_gives_it_its_own_size_on_the_slot(stage, catalog) -> None:
    stage, volume_id = fill_slot(stage, catalog, "table1", "top", TASK_PART)
    stage = resize_volume(stage, catalog, volume_id, 1, (2.0, 3.5))  # Drag the bottom right corner to the middle.
    volume = find_volume(stage, volume_id)

    assert volume.size[:2] == (0.6, 0.4)
    assert (volume.anchor.x, volume.anchor.y) == pytest.approx((-0.3, 0.2))


def test_dragging_the_top_right_corner_keeps_the_bottom_left(stage, catalog) -> None:
    stage, volume_id = add_volume(stage, catalog, (0.5, 0.5), (1.5, 1.5), LAYOUT_PART)
    stage = resize_volume(stage, catalog, volume_id, 2, (1.0, 2.0))
    volume = find_volume(stage, volume_id)

    assert volume.size[:2] == (0.5, 1.5)
    assert volume.anchor == FloorAnchor(0.75, 1.25, 0)  # Its bottom-left corner stays at (0.5, 0.5).
