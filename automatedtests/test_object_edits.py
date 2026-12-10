"""Tests for editing the objects of an environment and its shown task together."""

from dataclasses import replace
from pathlib import Path

import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.editor.editor_session import Document
from scene_toolkit.editor.object_edits import (
    Stage,
    add_object,
    delete_object,
    describe_objects,
    find_object,
    keep_anchors,
    move_object,
    rotate_object,
    set_object_anchor,
    set_object_properties,
)
from scene_toolkit.layout.item_edits import delete_item
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.layout.placed_objects import (
    CeilingAnchor,
    FloorAnchor,
    FreeAnchor,
    ObjectAnchor,
    PlacedObject,
    WallAnchor,
)
from scene_toolkit.layout.wall_edits import add_wall
from scene_toolkit.task.task_file import load_task

DATA = Path(__file__).parent / "data"
RADIUS = 0.15


@pytest.fixture(scope="module")
def catalog():
    return egghunt_catalog()


@pytest.fixture
def document() -> Stage:
    """The test room with its table, and the test task with an egg on the table."""

    return Stage(
        load_layout(DATA / "test_room" / "environment.json"), load_task(DATA / "test_room" / "tasks" / "test_task.json")
    )


def as_document(stage: Stage) -> Document:
    """Turn a stage into an environment document whose one task is the stage's task."""

    return Document(stage.layout, {"hunt": stage.task} if stage.task else {})


def with_basket_on_the_floor(stage: Stage) -> Stage:
    """Add a basket to the stage's task, standing on the floor at (3.3, 0.8)."""

    basket = PlacedObject("basket", "basket", FloorAnchor(3.3, 0.8, 0))
    return replace(stage, task=replace(stage.task, objects=[*stage.task.objects, basket]))


def test_table_moves_by_whole_grid_steps(document, catalog) -> None:
    new = move_object(document, catalog, "table1", (0.48, -1.02), RADIUS)

    assert find_object(new, "table1").anchor == FloorAnchor(2.5, 2.5, 0)
    assert find_object(document, "table1").anchor.x == 2.0


def test_egg_dragged_across_the_table_stays_on_it(document, catalog) -> None:
    new = move_object(document, catalog, "egg1", (0.3, 0.2), RADIUS)

    assert find_object(new, "egg1").anchor == ObjectAnchor("table1", 0.3, -0.1, 0, "top")


def test_egg_dragged_off_the_table_lands_on_the_floor(document, catalog) -> None:
    new = move_object(document, catalog, "egg1", (1.5, 0.0), RADIUS)

    assert find_object(new, "egg1").anchor == FloorAnchor(3.5, 3.2, 0)


def test_moving_an_unknown_object_is_refused(document, catalog) -> None:
    with pytest.raises(ValueError, match="Unknown object"):
        move_object(document, catalog, "w1", (1.0, 0.0), RADIUS)


def test_rotation_snaps_to_45_degrees_and_stays_between_0_and_360(document) -> None:
    assert find_object(rotate_object(document, "table1", 48.7), "table1").anchor.rotation == 45
    assert find_object(rotate_object(document, "table1", 31.6), "table1").anchor.rotation == 32
    assert find_object(rotate_object(document, "table1", -90.2), "table1").anchor.rotation == 270


def test_object_against_a_wall_cannot_be_turned(document) -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w3", "left", 1.0))
    document = replace(document, layout=replace(document.layout, objects=[*document.layout.objects, cabinet]))

    with pytest.raises(ValueError, match="faces away"):
        rotate_object(document, "cabinet1", 90)


def test_new_object_gets_a_fresh_id_in_its_part(document, catalog) -> None:
    new, egg_id = add_object(document, catalog, "egg", (2.0, 3.7), RADIUS, "task")

    assert egg_id == "egg2"
    assert new.task.objects[-1].anchor == ObjectAnchor("table1", 0.0, 0.2, 0, "top")
    assert len(new.layout.objects) == 1


def test_layout_objects_do_not_land_on_task_objects(document, catalog) -> None:
    # The basket is a task object, so a mug put in the layout above it stands on the floor.
    new, mug_id = add_object(with_basket_on_the_floor(document), catalog, "mug", (3.3, 0.8), RADIUS, "layout")

    assert find_object(new, mug_id).anchor == FloorAnchor(3.3, 0.8, 0)


def test_task_objects_need_a_task(document, catalog) -> None:
    with pytest.raises(ValueError, match="Pick a task"):
        add_object(replace(document, task=None), catalog, "egg", (1.0, 1.0), RADIUS, "task")


def test_properties_change_the_anchor_and_settings(document, catalog) -> None:
    new = set_object_properties(document, catalog, "table1", {"rotation": 45, "params": {"size": [1.0, 0.6, 0.7]}})

    table = find_object(new, "table1")
    assert table.anchor.rotation == 45
    assert table.params == {"size": [1.0, 0.6, 0.7]}


def test_the_slot_property_moves_an_object_into_another_slot_keeping_its_turn(document, catalog) -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", FloorAnchor(1.0, 4.0, 0))
    egg = replace(find_object(document, "egg1"), anchor=ObjectAnchor("cabinet1", 0.1, 0.05, 90, "top"))
    document = replace(
        document,
        layout=replace(document.layout, objects=[*document.layout.objects, cabinet]),
        task=replace(document.task, objects=[egg]),
    )

    new = set_object_properties(document, catalog, "egg1", {"slot": "drawer_2"})

    assert find_object(new, "egg1").anchor == ObjectAnchor("cabinet1", 0.0, 0.0, 90, "drawer_2")


def test_an_unknown_slot_or_an_object_on_the_floor_is_refused(document, catalog) -> None:
    with pytest.raises(ValueError, match="table1 has no slot drawer_1; it has top"):
        set_object_properties(document, catalog, "egg1", {"slot": "drawer_1"})
    with pytest.raises(ValueError, match="Only something resting on an object"):
        set_object_properties(with_basket_on_the_floor(document), catalog, "basket", {"slot": "top"})


def test_unknown_settings_and_fields_are_refused(document, catalog) -> None:
    with pytest.raises(ValueError, match="no setting color"):
        set_object_properties(document, catalog, "table1", {"params": {"color": "red"}})
    with pytest.raises(ValueError, match="no field along"):
        set_object_properties(document, catalog, "table1", {"along": 1.0})


def test_settings_that_do_not_build_are_refused(document, catalog) -> None:
    with pytest.raises(ValueError, match="can't be built"):
        set_object_properties(document, catalog, "table1", {"params": {"size": "big"}})


def test_deleting_the_table_puts_the_egg_on_the_floor_where_it_was(document, catalog) -> None:
    new = keep_anchors(as_document(document), as_document(delete_object(document, "table1")), catalog)

    assert new.tasks["hunt"].objects[0].anchor == FloorAnchor(2.0, 3.2, 0)


def test_splitting_a_wall_moves_its_cabinet_to_the_new_wall(document, catalog) -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w3", "left", 3.0))
    document = replace(document, layout=replace(document.layout, objects=[cabinet]), task=None)

    # A wall from the middle of w3 splits it at x = 2; the cabinet at x = 1 is on the new half, w5.
    layout, _ = add_wall(document.layout, (2.0, 5.0), (2.0, 4.0), RADIUS)
    new = keep_anchors(as_document(document), as_document(replace(document, layout=layout)), catalog)

    assert new.layout.objects[0].anchor == WallAnchor("w5", "left", 1.0)


def test_deleting_a_wall_leaves_its_cabinet_on_the_floor(document, catalog) -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w3", "left", 1.0))
    document = replace(document, layout=replace(document.layout, objects=[cabinet]), task=None)

    after = replace(document, layout=delete_item(document.layout, "w3"))
    new = keep_anchors(as_document(document), as_document(after), catalog)

    assert isinstance(new.layout.objects[0].anchor, FloorAnchor)


def test_described_objects_have_an_outline_and_a_tie(document, catalog) -> None:
    described = {item["id"]: item for item in describe_objects(document, catalog)}

    xs = sorted(x for x, _ in described["table1"]["outline"])
    assert (xs[0], xs[-1]) == (pytest.approx(1.4), pytest.approx(2.6))
    assert described["egg1"]["tie"] == (2.0, 3.5)
    assert described["table1"]["params"] == {"size": [1.2, 0.8, 0.75], "material": None}


def test_an_object_can_be_hung_from_the_ceiling_where_it_stands(document, catalog) -> None:
    before = find_object(document, "table1").anchor
    stage = set_object_anchor(document, catalog, "table1", "ceiling")
    anchor = find_object(stage, "table1").anchor

    assert isinstance(anchor, CeilingAnchor)
    assert (anchor.x, anchor.y, anchor.rotation) == (before.x, before.y, before.rotation)
    assert describe_objects(stage, catalog)[0]["anchor_kind"] == "ceiling"


def test_a_free_object_keeps_its_height(document, catalog) -> None:
    stage = set_object_anchor(document, catalog, "egg1", "free")
    egg = next(item for item in describe_objects(stage, catalog) if item["id"] == "egg1")

    assert isinstance(find_object(stage, "egg1").anchor, FreeAnchor)
    assert egg["pose"]["z"] > 0.7  # Still up at the table's height.


def test_moving_a_free_or_ceiling_object_keeps_its_kind(document, catalog) -> None:
    stage = set_object_anchor(document, catalog, "egg1", "free")
    z = find_object(stage, "egg1").anchor.z
    moved = move_object(stage, catalog, "egg1", (1.0, 0.0), RADIUS)
    anchor = find_object(moved, "egg1").anchor

    assert isinstance(anchor, FreeAnchor)
    assert anchor.z == z


def test_an_object_goes_against_the_nearest_wall(document, catalog) -> None:
    stage = set_object_anchor(document, catalog, "table1", "wall")

    assert isinstance(find_object(stage, "table1").anchor, WallAnchor)


def test_an_object_with_nothing_under_it_cant_be_put_on_an_object(document, catalog) -> None:
    with pytest.raises(ValueError, match="nothing under"):
        set_object_anchor(document, catalog, "table1", "object")


def test_unknown_anchor_kinds_are_refused(document, catalog) -> None:
    with pytest.raises(ValueError, match="attached to"):
        set_object_anchor(document, catalog, "table1", "sky")


def test_properties_change_a_free_objects_height(document, catalog) -> None:
    stage = set_object_anchor(document, catalog, "egg1", "free")
    stage = set_object_properties(stage, catalog, "egg1", {"z": "1.5"})

    assert find_object(stage, "egg1").anchor.z == 1.5
