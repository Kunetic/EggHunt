"""Finds the files of an environment: its layout and the tasks that take place in it.

An environment is a folder:

    <name>/
        environment.json     the layout: walls, doors, windows and furniture
        tasks/<task>.json    one file per task, like where the robot starts and which eggs it hunts

A task belongs to the environment whose folder it's in, so it can't point to the wrong layout,
and renaming or copying the folder takes its tasks along.
Names of environments and tasks may hold letters, digits, dashes and underscores.
"""

import re
from pathlib import Path

from scene_toolkit.layout.layout_file import Layout, load_layout
from scene_toolkit.task.task_file import Task, check_task, load_task

ENVIRONMENT_FILE = "environment.json"
TASKS_FOLDER = "tasks"
NAME_PATTERN = re.compile(r"[A-Za-z0-9_-]+")


def check_name(name: str) -> str:
    """Return a name for an environment or task, or raise a ValueError when it isn't plain."""

    if not NAME_PATTERN.fullmatch(name):
        raise ValueError("A name may only use letters, digits, - and _")

    return name


def environment_file(folder: Path) -> Path:
    """Return the layout file of an environment folder."""

    return folder / ENVIRONMENT_FILE


def task_file(folder: Path, name: str) -> Path:
    """Return where a task of an environment is kept."""

    return folder / TASKS_FOLDER / f"{check_name(name)}.json"


def task_names(folder: Path) -> list[str]:
    """Return the names of an environment's tasks, sorted; files with other names are left out."""

    paths = (folder / TASKS_FOLDER).glob("*.json")

    return sorted(path.stem for path in paths if NAME_PATTERN.fullmatch(path.stem))


def is_environment(folder: Path) -> bool:
    """Tell whether a folder holds an environment."""

    return environment_file(folder).is_file()


def find_environment(path: Path) -> tuple[Path, str | None]:
    """Return the environment folder and task name for a path to an environment folder, its layout or a task.

    The task name is None when the path isn't a task file.
    """

    path = path.resolve()
    if path.is_dir():
        folder, task = path, None
    elif path.name == ENVIRONMENT_FILE:
        folder, task = path.parent, None
    elif path.parent.name == TASKS_FOLDER:
        folder, task = path.parent.parent, path.stem
    else:
        raise ValueError(f"{path} is not an environment folder, its {ENVIRONMENT_FILE}, or one of its tasks")

    if not is_environment(folder):
        raise ValueError(f"{folder} has no {ENVIRONMENT_FILE}")

    return folder, task


def load_task_in_environment(task_path: Path) -> tuple[Layout, Task]:
    """Read a task and the layout of the environment it's in, and check that they fit together."""

    folder, _ = find_environment(task_path)
    layout = load_layout(environment_file(folder))
    task = load_task(task_path)
    check_task(task, layout)

    return layout, task
