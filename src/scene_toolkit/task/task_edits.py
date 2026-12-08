"""Edits the things in a task that the layout editor shows, like the robot's start spot.

They follow the same rules as furniture: moves are rounded to the grid and turns snap to 45 degrees.
Every function returns a new task; the old one is left unchanged.
"""

from dataclasses import replace

from scene_toolkit.layout.item_edits import shifted, turned
from scene_toolkit.layout.property_edits import read_numbers
from scene_toolkit.task.task_file import Task

ROBOT_ID = "robot"  # The robot's start spot has no id of its own in the task file; the editor calls it "robot".
TASK_ITEM_IDS = {ROBOT_ID}
ROBOT_FIELDS = {"x", "y", "rotation"}


def move_task_item(task: Task, item_id: str, delta_x: float, delta_y: float) -> Task:
    """Shift the robot's start spot, keeping its rotation."""

    check_task_item(item_id)

    return replace(task, robot_start=shifted(task.robot_start, delta_x, delta_y))


def rotate_task_item(task: Task, item_id: str, rotation: float) -> Task:
    """Turn the robot's start spot to an angle in degrees."""

    check_task_item(item_id)

    return replace(task, robot_start=turned(task.robot_start, rotation))


def set_task_properties(task: Task, item_id: str, values: dict[str, float]) -> Task:
    """Change the position or rotation of the robot's start spot."""

    check_task_item(item_id)
    numbers = read_numbers("robot", values, ROBOT_FIELDS)

    return replace(task, robot_start=replace(task.robot_start, **numbers))


def check_task_item(item_id: str) -> None:
    """Raise a ValueError for an id that isn't a task item."""

    if item_id not in TASK_ITEM_IDS:
        raise ValueError(f"Unknown task item {item_id}")
