"""Tests for working out where anchored objects end up: on the floor, against a wall, or on another object."""

import math
from dataclasses import replace

import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.layout.layout_file import Layout, Node, Wall
from scene_toolkit.layout.placed_objects import (
    CeilingAnchor,
    FloorAnchor,
    FreeAnchor,
    ObjectAnchor,
    PlacedObject,
    WallAnchor,
)
from scene_toolkit.placement.poses import resolve_poses
from scene_toolkit.prefabs.prefab_info import PrefabCatalog

CABINET_BACK = 0.225  # The cabinet's back is half its default depth behind its origin.
TABLE = PlacedObject("table1", "table", FloorAnchor(2.0, 3.0, 90), {"size": [1.2, 0.8, 0.75]})


@pytest.fixture(scope="module")
def catalog() -> PrefabCatalog:
    return egghunt_catalog()


def one_wall(start: tuple[float, float] = (0.0, 0.0), end: tuple[float, float] = (4.0, 0.0)) -> Layout:
    """A layout with one 10 cm thick wall."""

    nodes = {"n1": Node("n1", *start), "n2": Node("n2", *end)}

    return Layout(nodes=nodes, walls=[Wall("w1", "n1", "n2", 0.1, 2.5)], openings=[], objects=[])


def test_object_on_the_floor_is_where_its_anchor_says(catalog: PrefabCatalog) -> None:
    pose = resolve_poses(one_wall(), [TABLE], catalog)["table1"]

    assert (pose.x, pose.y, pose.z) == (2.0, 3.0, 0.0)
    assert pose.yaw == pytest.approx(math.pi / 2)


@pytest.mark.parametrize(("side", "expected_y", "expected_yaw"), [("left", 1, math.pi), ("right", -1, 0.0)])
def test_object_stands_with_its_back_against_the_wall(catalog, side, expected_y, expected_yaw) -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w1", side, along=1.5, gap=0.02))
    pose = resolve_poses(one_wall(), [cabinet], catalog)["cabinet1"]

    # Half the wall, the gap, and the cabinet's back lie between the wall's middle line and the cabinet's origin.
    assert pose.x == pytest.approx(1.5)
    assert pose.y == pytest.approx(expected_y * (0.05 + 0.02 + CABINET_BACK))
    assert math.cos(pose.yaw - expected_yaw) == pytest.approx(1.0)


def test_object_against_a_wall_follows_the_wall(catalog: PrefabCatalog) -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w1", "left", along=1.0))
    turned_wall = one_wall(end=(0.0, 4.0))  # Now the wall runs along +y, and its left side is -x.
    pose = resolve_poses(turned_wall, [cabinet], catalog)["cabinet1"]

    assert (pose.x, pose.y) == pytest.approx((-(0.05 + CABINET_BACK), 1.0))
    assert math.cos(pose.yaw + math.pi / 2) == pytest.approx(1.0)  # Turned -90 degrees, its back (+y) points at +x.


def test_object_in_a_slot_sits_on_the_slots_floor_and_turns_with_its_host(catalog: PrefabCatalog) -> None:
    mug = PlacedObject("mug1", "mug", ObjectAnchor("table1", x=0.3, y=0.0, rotation=10, slot="top"))
    pose = resolve_poses(one_wall(), [mug, TABLE], catalog)["mug1"]

    # The table is turned a quarter, so the slot's x runs along the world's y.
    assert (pose.x, pose.y, pose.z) == pytest.approx((2.0, 3.3, 0.75))
    assert pose.yaw == pytest.approx(math.radians(100))


def test_object_relative_to_another_without_a_slot_stays_on_its_level(catalog: PrefabCatalog) -> None:
    chair = PlacedObject("chair1", "table", ObjectAnchor("table1", x=0.0, y=-0.8, rotation=0))
    pose = resolve_poses(one_wall(), [TABLE, chair], catalog)["chair1"]

    assert (pose.x, pose.y, pose.z) == pytest.approx((2.8, 3.0, 0.0))


def test_unknown_slot_is_refused(catalog: PrefabCatalog) -> None:
    mug = PlacedObject("mug1", "mug", ObjectAnchor("table1", 0, 0, 0, slot="drawer_9"))

    with pytest.raises(ValueError, match="no slot named 'drawer_9'"):
        resolve_poses(one_wall(), [TABLE, mug], catalog)


def test_anchors_going_round_in_a_circle_are_refused(catalog: PrefabCatalog) -> None:
    first = replace(TABLE, anchor=ObjectAnchor("table2", 1, 0, 0))
    second = PlacedObject("table2", "table", ObjectAnchor("table1", 1, 0, 0))

    with pytest.raises(ValueError, match="in a circle"):
        resolve_poses(one_wall(), [first, second], catalog)


def test_object_on_a_wall_hangs_at_its_height(catalog: PrefabCatalog) -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w1", "left", along=1.5, height=1.2))
    pose = resolve_poses(one_wall(), [cabinet], catalog)["cabinet1"]

    assert pose.z == pytest.approx(1.2)


def test_object_on_the_ceiling_touches_it_with_its_top(catalog: PrefabCatalog) -> None:
    mug = PlacedObject("mug1", "mug", CeilingAnchor(1.0, 2.0, 0, gap=0.1))
    pose = resolve_poses(one_wall(), [mug], catalog)["mug1"]
    top = catalog.describe("mug").height

    # The wall is 2.5 m tall, so that's where the ceiling is.
    assert pose.z + top == pytest.approx(2.5 - 0.1)
    assert (pose.x, pose.y) == (1.0, 2.0)


def test_free_object_is_where_its_anchor_says(catalog: PrefabCatalog) -> None:
    egg = PlacedObject("egg1", "egg", FreeAnchor(1.0, 2.0, 1.5, 90))
    pose = resolve_poses(one_wall(), [egg], catalog)["egg1"]

    assert (pose.x, pose.y, pose.z) == (1.0, 2.0, 1.5)
    assert pose.yaw == pytest.approx(math.pi / 2)
