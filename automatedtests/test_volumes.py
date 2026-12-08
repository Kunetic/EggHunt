"""Tests for reading, writing and checking volumes in layout and task files."""

from dataclasses import replace
from pathlib import Path

import pytest

from scene_toolkit.layout.layout_file import check_layout, layout_to_dict, load_layout
from scene_toolkit.layout.placed_objects import FloorAnchor, ObjectAnchor, WallAnchor
from scene_toolkit.layout.volumes import Volume, check_volume, volume_from_dict, volume_to_dict
from scene_toolkit.task.task_file import check_task, load_task, task_from_dict, task_to_dict

DATA = Path(__file__).parent / "data" / "test_room"
ON_TABLE = Volume("top", ObjectAnchor("table1", 0.0, 0.0, 0, "top"), None, {"egg": 1, "mug": 2}, (1, 3))
ON_FLOOR = Volume("floor", FloorAnchor(1.0, 1.0, 0), (1.0, 0.8, 0.5), {"egg": 1}, (2, 2), gap=0.1, random_turn=False)


@pytest.mark.parametrize("volume", [ON_TABLE, ON_FLOOR])
def test_volumes_survive_a_round_trip_through_a_file(volume: Volume) -> None:
    assert volume_from_dict(volume_to_dict(volume)) == volume


def test_a_volume_that_fits_its_slot_has_no_size_in_the_file() -> None:
    assert "size" not in volume_to_dict(ON_TABLE)
    assert ON_TABLE.fits_slot


def test_layouts_and_tasks_keep_their_volumes_and_seed() -> None:
    layout = replace(load_layout(DATA / "environment.json"), volumes=[ON_TABLE], seed=12)
    task = replace(load_task(DATA / "tasks" / "test_task.json"), volumes=[ON_FLOOR], seed=34)

    data = layout_to_dict(layout)
    assert (data["seed"], len(data["volumes"])) == (12, 1)
    assert task_from_dict(task_to_dict(task)) == task


@pytest.mark.parametrize(
    ("volume", "reason"),
    [
        (replace(ON_FLOOR, size=None), "must sit in an object's slot"),
        (replace(ON_FLOOR, size=(1.0, 0.0, 1.0)), "above 0"),
        (replace(ON_FLOOR, prefabs={}), "at least one prefab"),
        (replace(ON_FLOOR, prefabs={"egg": 0}), "chance above 0"),
        (replace(ON_FLOOR, count=(3, 2)), "count"),
        (replace(ON_FLOOR, gap=-0.1), "negative gap"),
    ],
)
def test_volumes_that_make_no_sense_are_refused(volume: Volume, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        check_volume(volume)


def test_a_layout_volume_must_sit_on_something_real() -> None:
    layout = load_layout(DATA / "environment.json")

    with pytest.raises(ValueError, match="unknown wall"):
        check_layout(replace(layout, volumes=[replace(ON_FLOOR, anchor=WallAnchor("w9", "left", 1.0))]))
    with pytest.raises(ValueError, match="Duplicate ids"):
        check_layout(replace(layout, volumes=[replace(ON_TABLE, id="table1")]))


def test_a_task_volume_may_use_the_layouts_objects_but_not_its_ids() -> None:
    layout = load_layout(DATA / "environment.json")
    task = load_task(DATA / "tasks" / "test_task.json")

    check_task(replace(task, volumes=[ON_TABLE]), layout)
    with pytest.raises(ValueError, match="already in use"):
        check_task(replace(task, volumes=[replace(ON_FLOOR, id="table1")]), layout)
