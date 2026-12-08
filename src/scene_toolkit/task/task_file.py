"""Reads and writes task files.

A task file describes what happens in an environment: where the robot starts,
the objects the task adds, like eggs on a table or a basket on the floor, and volumes the task fills
with objects by chance, like eggs hidden around the room, with the seed that picks them.
Task objects use the same format as the environment's objects, and may be anchored to its
walls and objects. What the objects mean (which ones are eggs) is up to the project using them.

A task file lives in its environment's folder, in tasks/, so it needs no path to its layout:
see scene_toolkit.environment. All lengths are in meters and all rotations in degrees.
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from scene_toolkit.json_files import save_json
from scene_toolkit.layout.layout_file import Layout, check_anchors
from scene_toolkit.layout.placed_objects import PlacedObject, object_from_dict, object_to_dict
from scene_toolkit.layout.volumes import Volume, check_volume, volume_from_dict, volume_to_dict

TASK_VERSION = 4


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
    volumes: list[Volume] = field(default_factory=list)
    seed: int = 0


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
        volumes=[volume_from_dict(volume) for volume in data.get("volumes", [])],
        seed=data.get("seed", 0),
    )


def task_to_dict(task: Task) -> dict:
    """Turn a task into plain data in the same shape as a task file."""

    return {
        "version": TASK_VERSION,
        "robot_start": asdict(task.robot_start),
        "objects": [object_to_dict(item) for item in task.objects],
        "volumes": [volume_to_dict(volume) for volume in task.volumes],
        "seed": task.seed,
    }


def save_task(task: Task, path: Path) -> None:
    """Write a task to a file, safely for programs watching it."""

    save_json(task_to_dict(task), path)


def check_task(task: Task, layout: Layout) -> None:
    """Raise a ValueError when the task's objects or volumes clash with the layout's ids or are anchored to nothing.

    Volumes may only be anchored to objects in the files, not to objects other volumes spawn.
    """

    layout_items = [*layout.walls, *layout.openings, *layout.objects, *layout.volumes]
    layout_ids = {*layout.nodes, *(item.id for item in layout_items)}
    task_ids = [item.id for item in [*task.objects, *task.volumes]]

    duplicates = sorted({item_id for item_id in task_ids if task_ids.count(item_id) > 1 or item_id in layout_ids})
    if duplicates:
        raise ValueError(f"Task object ids already in use: {duplicates}")

    object_ids = {*(item.id for item in task.objects), *(item.id for item in layout.objects)}
    check_anchors(task.objects, layout, object_ids)
    check_anchors(task.volumes, layout, object_ids)
    for volume in task.volumes:
        check_volume(volume)
