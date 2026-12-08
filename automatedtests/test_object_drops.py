"""Tests for what an object is anchored to when it's put down: a surface, a wall, or the floor."""

import math

import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.layout.layout_file import Layout, Node, Wall
from scene_toolkit.layout.placed_objects import FloorAnchor, ObjectAnchor, PlacedObject, WallAnchor
from scene_toolkit.placement.object_drops import moved_object, new_object
from scene_toolkit.placement.poses import resolve_poses
from scene_toolkit.prefabs.prefab_info import PrefabCatalog

SNAP = 0.15  # Meters; about what the editor sends at a normal zoom.
CABINET_BACK = 0.225
TABLE = PlacedObject("table1", "table", FloorAnchor(2.0, 2.0, 0), {"size": [1.2, 0.8, 0.75]})


@pytest.fixture(scope="module")
def catalog() -> PrefabCatalog:
    return egghunt_catalog()


def room() -> Layout:
    """A layout with one wall along the x-axis, 10 cm thick."""

    nodes = {"n1": Node("n1", 0.0, 0.0), "n2": Node("n2", 4.0, 0.0)}

    return Layout(nodes=nodes, walls=[Wall("w1", "n1", "n2", 0.1, 2.5)], openings=[], objects=[TABLE])


def put_down(catalog: PrefabCatalog, prefab: str, point: tuple[float, float]) -> PlacedObject:
    layout = room()
    poses = resolve_poses(layout, layout.objects, catalog)

    return new_object(layout, catalog, layout.objects, poses, prefab, point, SNAP, {"table1", "mug1"})


def test_new_object_gets_a_free_id_and_stands_on_the_grid(catalog: PrefabCatalog) -> None:
    mug = put_down(catalog, "mug", (0.73, 3.48))

    assert mug.id == "mug2"
    assert mug.anchor == FloorAnchor(0.7, 3.5, 0)


def test_movable_object_dropped_over_a_table_lands_on_its_top(catalog: PrefabCatalog) -> None:
    mug = put_down(catalog, "mug", (2.3, 1.9))

    assert mug.anchor == ObjectAnchor("table1", 0.3, -0.1, 0, slot="top")


def test_fixed_furniture_near_a_wall_snaps_against_it(catalog: PrefabCatalog) -> None:
    # The cabinet's back would be 8 cm from the wall's face: close enough to snap.
    cabinet = put_down(catalog, "cabinet", (1.0, 0.05 + CABINET_BACK + 0.08))

    assert cabinet.anchor == WallAnchor("w1", "left", 1.0, 0.0)


def test_fixed_furniture_on_the_other_side_snaps_to_that_side(catalog: PrefabCatalog) -> None:
    cabinet = put_down(catalog, "cabinet", (2.0, -(0.05 + CABINET_BACK)))

    assert cabinet.anchor == WallAnchor("w1", "right", 2.0, 0.0)


def test_fixed_furniture_far_from_walls_stands_on_the_floor(catalog: PrefabCatalog) -> None:
    assert isinstance(put_down(catalog, "cabinet", (1.0, 1.0)).anchor, FloorAnchor)


def test_fixed_furniture_dropped_over_a_table_stays_on_the_floor(catalog: PrefabCatalog) -> None:
    assert isinstance(put_down(catalog, "cabinet", (2.0, 2.0)).anchor, FloorAnchor)


def test_moving_off_the_table_puts_a_mug_on_the_floor_where_it_was_dropped(catalog: PrefabCatalog) -> None:
    layout = room()
    mug = PlacedObject("mug1", "mug", ObjectAnchor("table1", 0.0, 0.0, 30, slot="top"))
    poses = resolve_poses(layout, [*layout.objects, mug], catalog)

    moved = moved_object(layout, catalog, mug, layout.objects, poses, (1.02, 0.0), SNAP)

    assert moved.anchor == FloorAnchor(3.0, 2.0, 30)


def test_dragging_a_wall_cabinet_along_the_wall_keeps_it_there(catalog: PrefabCatalog) -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w1", "left", 1.0))
    layout = room()
    poses = resolve_poses(layout, [cabinet], catalog)

    moved = moved_object(layout, catalog, cabinet, layout.objects, poses, (0.98, 0.04), SNAP)

    assert moved.anchor == WallAnchor("w1", "left", 2.0, 0.0)
    assert math.cos(poses["cabinet1"].yaw - math.pi) == pytest.approx(1.0)


def test_object_cannot_land_on_something_that_rests_on_it(catalog: PrefabCatalog) -> None:
    layout = room()
    lower = PlacedObject("mug1", "mug", FloorAnchor(1.0, 1.0, 0))
    upper = PlacedObject("mug2", "mug", ObjectAnchor("mug1", 0, 0, 0))
    poses = resolve_poses(layout, [*layout.objects, lower, upper], catalog)

    moved = moved_object(layout, catalog, lower, [*layout.objects, lower, upper], poses, (0.0, 0.0), SNAP)

    assert moved.anchor == FloorAnchor(1.0, 1.0, 0)
