"""Tests for reading and writing task files."""

import json
from pathlib import Path

from egghunt.task.task_file import is_task_file, load_task, save_task

DATA = Path(__file__).parent / "data"


def test_task_points_to_its_layout() -> None:
    task = load_task(DATA / "test_task.json")

    assert task.layout_path == (DATA / "test_room.json").resolve()
    assert [egg.table for egg in task.eggs] == ["table1"]


def test_only_task_files_count_as_tasks() -> None:
    assert is_task_file(DATA / "test_task.json")
    assert not is_task_file(DATA / "test_room.json")


def test_saved_task_keeps_the_layout_path_relative(tmp_path: Path) -> None:
    task = load_task(DATA / "test_task.json")
    folder = tmp_path / "tasks"
    folder.mkdir()

    save_task(task, folder / "copy.json")

    saved = json.loads((folder / "copy.json").read_text())
    assert not Path(saved["layout"]).is_absolute()
    assert load_task(folder / "copy.json").layout_path == task.layout_path
