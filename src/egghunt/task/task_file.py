"""Reads and writes task files.

A task file describes what happens in one layout: where the robot starts,
where the basket stands, and which eggs to place. It points to its layout file,
so one layout can be used by many tasks. The layout path is stored relative
to the task file, so the files can move together.
All lengths are in meters and all rotations in degrees.
"""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from scene_toolkit.json_files import save_json

TASK_VERSION = 1


@dataclass(frozen=True)
class RobotStart:
    """Where the robot stands and which way it faces when the scene starts."""

    x: float
    y: float
    rotation: float


@dataclass(frozen=True)
class Basket:
    """Where the basket for the eggs stands on the floor."""

    x: float
    y: float
    rotation: float


@dataclass(frozen=True)
class EggSpot:
    """An egg to place, and the table to place it on."""

    id: str
    table: str


@dataclass(frozen=True)
class Task:
    """Everything in one task file."""

    layout_path: Path
    robot_start: RobotStart
    basket: Basket
    eggs: list[EggSpot]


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
        basket=Basket(**data["basket"]),
        eggs=[EggSpot(**egg) for egg in data.get("eggs", [])],
    )


def task_to_dict(task: Task, path: Path) -> dict:
    """Turn a task into plain data in the same shape as a task file saved at path."""

    return {
        "version": TASK_VERSION,
        "layout": Path(os.path.relpath(task.layout_path, path.parent)).as_posix(),
        "robot_start": asdict(task.robot_start),
        "basket": asdict(task.basket),
        "eggs": [asdict(egg) for egg in task.eggs],
    }


def save_task(task: Task, path: Path) -> None:
    """Write a task to a file, safely for programs watching it."""

    save_json(task_to_dict(task, path), path)
