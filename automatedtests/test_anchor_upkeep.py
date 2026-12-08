"""Tests for keeping anchors right when walls are split, joined or deleted, and when hosts are deleted."""

import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.layout.item_edits import delete_item
from scene_toolkit.layout.layout_file import Layout, Node, Wall
from scene_toolkit.layout.placed_objects import FloorAnchor, ObjectAnchor, PlacedObject, WallAnchor
from scene_toolkit.layout.wall_edits import split_wall
from scene_toolkit.placement.anchor_upkeep import reattach_wall_anchors, release_orphans
from scene_toolkit.placement.poses import resolve_poses

CABINET_BACK = 0.225


def straight_wall(objects: list[PlacedObject]) -> Layout:
    nodes = {"n1": Node("n1", 0.0, 0.0), "n2": Node("n2", 4.0, 0.0)}

    return Layout(nodes=nodes, walls=[Wall("w1", "n1", "n2", 0.1, 2.5)], openings=[], objects=objects)


def test_split_moves_the_anchor_to_the_half_it_stands_on() -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w1", "left", 3.0))
    before = straight_wall([cabinet])
    after, _ = split_wall(before, "w1", 2.0, 0.0)

    [moved] = reattach_wall_anchors(before, after, before.objects)

    second_half = next(wall for wall in after.walls if wall.id != "w1")
    assert moved.anchor == WallAnchor(second_half.id, "left", 1.0)


def test_object_on_the_first_half_keeps_its_place() -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w1", "right", 1.0))
    before = straight_wall([cabinet])
    after, _ = split_wall(before, "w1", 2.0, 0.0)

    assert reattach_wall_anchors(before, after, before.objects)[0].anchor == WallAnchor("w1", "right", 1.0)


def test_joined_wall_keeps_the_object_on_its_side_and_spot() -> None:
    # Two walls in a line with a branch at the corner; deleting the branch joins the two into one wall.
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w2", "left", 1.0))
    nodes = {"n1": Node("n1", 0, 0), "n2": Node("n2", 2, 0), "n3": Node("n3", 4, 0), "n4": Node("n4", 2, 2)}
    walls = [Wall("w1", "n1", "n2", 0.1, 2.5), Wall("w2", "n2", "n3", 0.1, 2.5), Wall("w3", "n2", "n4", 0.1, 2.5)]
    before = Layout(nodes, walls, [], [cabinet])
    after = delete_item(before, "w3")
    assert len(after.walls) == 1

    [moved] = reattach_wall_anchors(before, after, before.objects)

    assert moved.anchor == WallAnchor(after.walls[0].id, "left", 3.0)


def test_object_against_a_deleted_wall_stays_where_it_stood() -> None:
    cabinet = PlacedObject("cabinet1", "cabinet", WallAnchor("w1", "left", 1.0))
    before = straight_wall([cabinet])
    poses_before = resolve_poses(before, before.objects, egghunt_catalog())
    after = Layout(before.nodes, [], [], before.objects)

    [kept] = release_orphans(after, after.objects, {"cabinet1"}, poses_before)

    assert kept.anchor == FloorAnchor(1.0, round(0.05 + CABINET_BACK, 6), 180)


def test_object_on_a_deleted_host_stays_where_it_stood_on_the_floor() -> None:
    table = PlacedObject("table1", "table", FloorAnchor(2.0, 2.0, 0))
    mug = PlacedObject("mug1", "mug", ObjectAnchor("table1", 0.2, 0.0, 0, slot="top"))
    before = straight_wall([table, mug])
    poses_before = resolve_poses(before, before.objects, egghunt_catalog())

    [kept] = release_orphans(before, [mug], {"mug1"}, poses_before)

    assert kept.anchor == FloorAnchor(2.2, 2.0, 0)
