"""Tests for editing the task items the layout editor shows, like the robot's start spot."""

from pathlib import Path

import pytest

from scene_toolkit.task.task_edits import move_task_item, rotate_task_item, set_task_properties
from scene_toolkit.task.task_file import load_task

TEST_TASK = Path(__file__).parent / "data" / "test_room" / "tasks" / "test_task.json"


@pytest.fixture
def task():
    return load_task(TEST_TASK)


def test_robot_start_moves_by_grid_steps_and_keeps_its_rotation(task) -> None:
    new = move_task_item(task, "robot", 1.02, 0.48)

    assert (new.robot_start.x, new.robot_start.y, new.robot_start.rotation) == (2.5, 2.0, 90)
    assert task.robot_start.x == 1.5


def test_robot_start_rotation_snaps_and_wraps(task) -> None:
    assert rotate_task_item(task, "robot", -88).robot_start.rotation == 270
    assert rotate_task_item(task, "robot", 350.4).robot_start.rotation == 350


def test_robot_start_properties_change(task) -> None:
    new = set_task_properties(task, "robot", {"x": "2", "rotation": 0})

    assert (new.robot_start.x, new.robot_start.y, new.robot_start.rotation) == (2.0, 1.5, 0.0)


def test_unknown_task_item_and_field_are_refused(task) -> None:
    with pytest.raises(ValueError, match="Unknown task item"):
        move_task_item(task, "table1", 1.0, 0.0)
    with pytest.raises(ValueError, match="has no field"):
        set_task_properties(task, "robot", {"width": 1})
