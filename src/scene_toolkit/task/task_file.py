"""Reads and writes task files.

A task file describes what happens in one layout: where the robot starts,
and the objects the task adds, like eggs on a table or a basket on the floor.
Task objects use the same format as layout objects, and may be anchored to the layout's
walls and objects. What the objects mean (which ones are eggs) is up to the project using them.

A task file points to its layout file, so one layout can be used by many tasks.
The layout path is stored relative to the task file, so the files can move together.
All lengths are in meters and all rotations in degrees.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from scene_toolkit.json_files import save_json
from scene_toolkit.layout.layout_file import Layout, check_anchors
from scene_toolkit.layout.placed_objects import PlacedObject, object_from_dict, object_to_dict

TASK_VERSION = 2


@dataclass(frozen=True)
class RobotStart:
    """Where the robot stands and which way it faces when the scene starts."""

    x: float
    y: float
    rotation: float


@dataclass(frozen=True)
class Task:
    """Everything in one task file."""

    layout_path: Path
    robot_start: RobotStart
    objects: list[PlacedObject]


def is_task_file(path: Path) -> bool:
    """Tell whether a JSON file is a task file rather than a layout file."""

    return "layout" in json.loads(path.read_text())


def load_task(path: Path) -> Task:
    """Read a task file."""

    data = json.loads(path.read_text())
    if data.get("version") != TASK_VERSION:
        raise ValueError(f"{path}: expected task version {TASK_VERSION}, got {data.get('version')}")

    return Task(
        layout_path=(path.parent / data["layout"]).resolve(),
        robot_start=RobotStart(**data["robot_start"]),
        objects=[object_from_dict(item) for item in data.get("objects", [])],
    )


def task_to_dict(task: Task, path: Path) -> dict:
    """Turn a task into plain data in the same shape as a task file saved at path."""

    return {
        "version": TASK_VERSION,
        "layout": task.layout_path.relative_to(path.resolve().parent, walk_up=True).as_posix(),
        "robot_start": asdict(task.robot_start),
        "objects": [object_to_dict(item) for item in task.objects],
    }


def save_task(task: Task, path: Path) -> None:
    """Write a task to a file, safely for programs watching it."""

    save_json(task_to_dict(task, path), path)


def check_task(task: Task, layout: Layout) -> None:
    """Raise a ValueError when the task's objects clash with the layout's ids or are anchored to nothing."""

    layout_ids = {*layout.nodes, *(item.id for item in [*layout.walls, *layout.openings, *layout.objects])}
    task_ids = [item.id for item in task.objects]

    duplicates = sorted({item_id for item_id in task_ids if task_ids.count(item_id) > 1 or item_id in layout_ids})
    if duplicates:
        raise ValueError(f"Task object ids already in use: {duplicates}")

    check_anchors(task.objects, layout, {*task_ids, *(item.id for item in layout.objects)})
