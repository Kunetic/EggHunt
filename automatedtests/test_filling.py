"""Tests for filling an environment's volumes and then its task's, before building the scene."""

from dataclasses import replace
from pathlib import Path

import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.layout.placed_objects import FloorAnchor, ObjectAnchor
from scene_toolkit.layout.volumes import Volume
from scene_toolkit.spawning.filling import describe_left_out, fill_volumes
from scene_toolkit.task.task_file import load_task

DATA = Path(__file__).parent / "data" / "test_room"
CLUTTER = Volume("clutter", ObjectAnchor("table1", 0.0, 0.0, 0, "top"), None, {"mug": 1}, (2, 3))
EGGS = Volume("eggs", FloorAnchor(1.0, 1.5, 0), (1.0, 1.0, 0.3), {"egg": 1}, (2, 2))


@pytest.fixture(scope="module")
def catalog():
    return egghunt_catalog()


def test_spawned_objects_join_the_layouts_and_the_tasks_objects(catalog) -> None:
    layout = replace(load_layout(DATA / "environment.json"), volumes=[CLUTTER], seed=3)
    task = replace(load_task(DATA / "tasks" / "test_task.json"), volumes=[EGGS], seed=5)

    filled = fill_volumes(layout, task, catalog)
    layout_ids = [item.id for item in filled.layout.objects]
    task_ids = [item.id for item in filled.task.objects]

    assert layout_ids[0] == "table1" and len(layout_ids) >= 3
    assert task_ids[-2:] == ["eggs_1", "eggs_2"]
    assert filled.layout.volumes == [CLUTTER]


def test_a_seed_handed_in_replaces_the_files_seeds(catalog) -> None:
    layout = replace(load_layout(DATA / "environment.json"), volumes=[CLUTTER], seed=3)

    from_file = fill_volumes(layout, None, catalog)
    same = fill_volumes(replace(layout, seed=99), None, catalog, seed=3)
    other = fill_volumes(layout, None, catalog, seed=99)

    assert same.layout.objects == from_file.layout.objects
    assert other.layout.objects != from_file.layout.objects


def test_left_out_objects_are_described() -> None:
    assert describe_left_out({}) == ""
    assert describe_left_out({"eggs": 2}) == "Objects that didn't fit: 2 in volume eggs"
