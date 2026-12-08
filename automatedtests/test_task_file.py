"""Tests for reading and writing task files."""

import json
from pathlib import Path

import pytest

from scene_toolkit.task.task_file import TASK_VERSION, load_task, save_task

TEST_TASK = Path(__file__).parent / "data" / "test_room" / "tasks" / "test_task.json"


def test_task_has_its_robot_start_and_objects() -> None:
    task = load_task(TEST_TASK)

    assert (task.robot_start.x, task.robot_start.y, task.robot_start.rotation) == (1.5, 1.5, 90)
    assert [(item.id, item.prefab) for item in task.objects] == [("basket", "basket"), ("egg1", "egg")]
    assert task.objects[1].anchor.object == "table1" and task.objects[1].anchor.slot == "top"


def test_saved_task_reads_back_the_same(tmp_path: Path) -> None:
    task = load_task(TEST_TASK)
    save_task(task, tmp_path / "copy.json")

    assert load_task(tmp_path / "copy.json") == task
    assert "layout" not in json.loads((tmp_path / "copy.json").read_text())


def test_older_task_versions_are_refused(tmp_path: Path) -> None:
    data = json.loads(TEST_TASK.read_text())
    (tmp_path / "old.json").write_text(json.dumps({**data, "version": TASK_VERSION - 1}))

    with pytest.raises(ValueError, match="expected task version"):
        load_task(tmp_path / "old.json")
