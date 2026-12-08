"""Reads and writes task files.

A task file describes what happens in an environment: where the robot starts,
and the objects the task adds, like eggs on a table or a basket on the floor.
Task objects use the same format as the environment's objects, and may be anchored to its
walls and objects. What the objects mean (which ones are eggs) is up to the project using them.

A task file lives in its environment's folder, in tasks/, so it needs no path to its layout:
see scene_toolkit.environment. All lengths are in meters and all rotations in degrees.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from scene_toolkit.json_files import save_json
from scene_toolkit.layout.layout_file import Layout, check_anchors
from scene_toolkit.layout.placed_objects import PlacedObject, object_from_dict, object_to_dict

TASK_VERSION = 3


@dataclass(frozen=True)
class RobotStart:
    """Where the robot stands and which way it faces when the scene starts."""

    x: float
    y: float
    rotation: float


@dataclass(frozen=True)
class Task:
    """Everything in one task file."""

    robot_start: RobotStart
    objects: list[PlacedObject]


def load_task(path: Path) -> Task:
    """Read a task file."""

    data = json.loads(path.read_text())
    if data.get("version") != TASK_VERSION:
        raise ValueError(f"{path}: expected task version {TASK_VERSION}, got {data.get('version')}")

    return task_from_dict(data)


def task_from_dict(data: dict) -> Task:
    """Turn plain data in the shape of a task file into a task."""

    return Task(
        robot_start=RobotStart(**data["robot_start"]),
        objects=[object_from_dict(item) for item in data.get("objects", [])],
    )


def task_to_dict(task: Task) -> dict:
    """Turn a task into plain data in the same shape as a task file."""

    return {
        "version": TASK_VERSION,
        "robot_start": asdict(task.robot_start),
        "objects": [object_to_dict(item) for item in task.objects],
    }


def save_task(task: Task, path: Path) -> None:
    """Write a task to a file, safely for programs watching it."""

    save_json(task_to_dict(task), path)


def check_task(task: Task, layout: Layout) -> None:
    """Raise a ValueError when the task's objects clash with the layout's ids or are anchored to nothing."""

    layout_ids = {*layout.nodes, *(item.id for item in [*layout.walls, *layout.openings, *layout.objects])}
    task_ids = [item.id for item in task.objects]

    duplicates = sorted({item_id for item_id in task_ids if task_ids.count(item_id) > 1 or item_id in layout_ids})
    if duplicates:
        raise ValueError(f"Task object ids already in use: {duplicates}")

    check_anchors(task.objects, layout, {*task_ids, *(item.id for item in layout.objects)})
