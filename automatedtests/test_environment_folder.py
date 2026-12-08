"""Tests for finding an environment's layout and tasks from its folder."""

from pathlib import Path

import pytest

from scene_toolkit.environment.environment_folder import (
    find_environment,
    load_task_in_environment,
    task_file,
    task_names,
)

TEST_ROOM = Path(__file__).parent / "data" / "test_room"


def test_environment_is_found_from_its_folder_its_layout_or_a_task() -> None:
    folder = TEST_ROOM.resolve()

    assert find_environment(TEST_ROOM) == (folder, None)
    assert find_environment(TEST_ROOM / "environment.json") == (folder, None)
    assert find_environment(TEST_ROOM / "tasks" / "test_task.json") == (folder, "test_task")


def test_other_paths_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no environment.json"):
        find_environment(tmp_path)
    with pytest.raises(ValueError, match="not an environment"):
        find_environment(tmp_path / "loose.json")


def test_tasks_are_listed_by_name() -> None:
    assert task_names(TEST_ROOM) == ["test_task"]
    assert task_file(TEST_ROOM, "test_task") == TEST_ROOM / "tasks" / "test_task.json"


def test_task_names_must_be_plain() -> None:
    with pytest.raises(ValueError, match="only use letters"):
        task_file(TEST_ROOM, "../escape")


def test_a_task_loads_with_its_environment() -> None:
    layout, task = load_task_in_environment(TEST_ROOM / "tasks" / "test_task.json")

    assert [item.id for item in layout.objects] == ["table1"]
    assert task.objects[1].anchor.object == "table1"
