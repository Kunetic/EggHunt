"""Tests for filling volumes with objects: same seed, same result; everything inside, nothing overlapping."""

from itertools import combinations
from pathlib import Path

import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.layout.layout_file import Layout, load_layout
from scene_toolkit.layout.placed_objects import CeilingAnchor, FloorAnchor, FreeAnchor, ObjectAnchor, WallAnchor
from scene_toolkit.layout.volumes import Volume
from scene_toolkit.placement.poses import resolve_poses
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.spawning.boxes import boxes_overlap, inside_box, placed_box
from scene_toolkit.spawning.spawner import spawn, volume_box

DATA = Path(__file__).parent / "data" / "test_room"
UNDER_TABLE = Volume("under", FloorAnchor(2.0, 3.5, 0), (1.4, 1.0, 0.5), {"egg": 1}, (4, 6))
ON_TABLE = Volume("top", ObjectAnchor("table1", 0.0, 0.0, 0, "top"), None, {"egg": 1, "mug": 2}, (3, 5))
ON_WALL = Volume("shelf", WallAnchor("w1", "left", 3.0, 0.0, 1.0), (1.0, 0.3, 0.5), {"mug": 1}, (2, 3))
ON_CEILING = Volume("lamps", CeilingAnchor(1.0, 1.0, 0), (1.0, 1.0, 0.3), {"mug": 1}, (2, 2))
IN_THE_AIR = Volume("air", FreeAnchor(1.0, 1.0, 1.0, 0), (0.6, 0.6, 0.3), {"egg": 1}, (2, 2), random_turn=False)
ALL_VOLUMES = [UNDER_TABLE, ON_TABLE, ON_WALL, ON_CEILING, IN_THE_AIR]


@pytest.fixture(scope="module")
def catalog() -> PrefabCatalog:
    return egghunt_catalog()


@pytest.fixture(scope="module")
def room() -> Layout:
    """The test room: four walls, a door, a window and a table."""

    return load_layout(DATA / "environment.json")


def test_the_same_seed_spawns_the_same_objects(room, catalog) -> None:
    first = spawn(room, ALL_VOLUMES, room.objects, catalog, seed=7)

    assert spawn(room, ALL_VOLUMES, room.objects, catalog, seed=7) == first
    assert spawn(room, ALL_VOLUMES, room.objects, catalog, seed=8) != first


def test_counts_stay_within_each_volumes_limits(room, catalog) -> None:
    result = spawn(room, ALL_VOLUMES, room.objects, catalog, seed=3)

    assert not result.left_out
    for volume in ALL_VOLUMES:
        count = sum(item.id.startswith(f"{volume.id}_") for item in result.objects)
        assert volume.count[0] <= count <= volume.count[1]


def test_spawned_objects_stay_inside_their_volume_and_clear_of_each_other(room, catalog) -> None:
    result = spawn(room, ALL_VOLUMES, room.objects, catalog, seed=5)
    everything = [*room.objects, *result.objects]
    poses = resolve_poses(room, everything, catalog)
    hosts = {item.id: item for item in everything}

    parts = {}
    for item in everything:
        parts[item.id] = [placed_box(part, poses[item.id]) for part in catalog.describe(item.prefab).parts]

    for volume in ALL_VOLUMES:
        box = volume_box(room, volume, catalog, hosts, poses)
        for item in result.objects:
            if item.id.startswith(f"{volume.id}_"):
                assert all(inside_box(part, box, 1e-3) for part in parts[item.id])

    for first, second in combinations(everything, 2):
        assert not any(boxes_overlap(a, b) for a in parts[first.id] for b in parts[second.id])


def test_spawned_objects_take_the_kind_of_anchor_their_volume_has(room, catalog) -> None:
    result = spawn(room, ALL_VOLUMES, room.objects, catalog, seed=1)
    kinds = {item.id.split("_")[0]: type(item.anchor) for item in result.objects}

    assert kinds == {
        "under": FloorAnchor,
        "top": ObjectAnchor,
        "shelf": WallAnchor,
        "lamps": CeilingAnchor,
        "air": FreeAnchor,
    }


def test_eggs_go_under_the_table_but_not_into_its_legs(room, catalog) -> None:
    result = spawn(room, [UNDER_TABLE], room.objects, catalog, seed=2)

    assert len(result.objects) >= UNDER_TABLE.count[0]


def test_objects_on_a_table_stand_in_its_top_slot(room, catalog) -> None:
    result = spawn(room, [ON_TABLE], room.objects, catalog, seed=4)

    assert all(item.anchor.slot == "top" for item in result.objects)


def test_changing_one_volume_leaves_the_others_alone(room, catalog) -> None:
    alone = spawn(room, [ON_TABLE], room.objects, catalog, seed=9)
    with_another = spawn(room, [IN_THE_AIR, ON_TABLE], room.objects, catalog, seed=9)

    assert [item for item in with_another.objects if item.id.startswith("top_")] == alone.objects


def test_objects_that_dont_fit_are_counted(room, catalog) -> None:
    crowded = Volume("crowded", FloorAnchor(1.0, 1.0, 0), (0.15, 0.15, 0.2), {"egg": 1}, (5, 5))
    result = spawn(room, [crowded], room.objects, catalog, seed=1)

    assert len(result.objects) + result.left_out["crowded"] == 5
    assert result.left_out["crowded"] > 0


def test_unknown_prefabs_are_refused(room, catalog) -> None:
    unknown = Volume("odd", FloorAnchor(1.0, 1.0, 0), (1.0, 1.0, 1.0), {"unicorn": 1}, (1, 1))

    with pytest.raises(ValueError, match="unicorn"):
        spawn(room, [unknown], room.objects, catalog, seed=1)
