"""The files the layout editor works with: where layouts and tasks are kept, and where its preview goes.

The editor works on a preview copy, so the real files only change on Save.
The project says which folders to use, so the editor isn't tied to one project's folder layout.
Files are picked by name, like "kitchen", and kept as <folder>/<name>.json.
"""

import re
from dataclasses import dataclass, replace
from pathlib import Path

from scene_toolkit.layout.layout_file import Layout, Node, Wall
from scene_toolkit.task.task_file import load_task, save_task

LAYOUT_KIND = "layout"
TASK_KIND = "task"

# File names may hold letters, digits, dashes and underscores, so they work everywhere.
NAME_PATTERN = re.compile(r"[A-Za-z0-9_-]+")

# A new layout starts as one empty room of this size, in meters, with walls like these.
NEW_ROOM_SIZE = (4.0, 5.0)
NEW_WALL_THICKNESS = 0.1
NEW_WALL_HEIGHT = 2.5


@dataclass(frozen=True)
class EditorFolders:
    """Where layout files and task files are kept, and where the editor writes its preview."""

    layouts: Path
    tasks: Path
    preview: Path

    def folder_for(self, kind: str) -> Path:
        """Return the folder for layout or task files."""

        return {LAYOUT_KIND: self.layouts, TASK_KIND: self.tasks}[kind]

    def path_for(self, kind: str, name: str) -> Path:
        """Return where a layout or task file with this name is kept; refuse names that aren't plain."""

        if not NAME_PATTERN.fullmatch(name):
            raise ValueError("A name may only use letters, digits, - and _")

        return (self.folder_for(kind) / f"{name}.json").resolve()

    @property
    def preview_main(self) -> Path:
        """The preview of the open file: a task, or a layout when only a layout is open."""

        return self.preview / "preview.json"

    @property
    def preview_layout(self) -> Path:
        """The preview of the open task's layout."""

        return self.preview / "preview_layout.json"

    def names(self, kind: str) -> list[str]:
        """Return the names of the layout or task files, sorted; files with other names are left out."""

        paths = self.folder_for(kind).glob("*.json")

        return sorted(path.stem for path in paths if NAME_PATTERN.fullmatch(path.stem))


def new_room() -> Layout:
    """Return a layout with one empty room, its corner at the origin."""

    width, depth = NEW_ROOM_SIZE
    corners = [(0.0, 0.0), (width, 0.0), (width, depth), (0.0, depth)]
    nodes = {f"n{number}": Node(f"n{number}", x, y) for number, (x, y) in enumerate(corners, start=1)}
    walls = [
        Wall(f"w{number}", f"n{number}", f"n{number % 4 + 1}", NEW_WALL_THICKNESS, NEW_WALL_HEIGHT)
        for number in range(1, 5)
    ]

    return Layout(nodes=nodes, walls=walls, openings=[], objects=[])


def point_tasks_to(folders: EditorFolders, old_layout: Path, new_layout: Path) -> list[str]:
    """Make every task file that uses a layout use it at its new path; return the names of the changed tasks."""

    changed = []
    for name in folders.names(TASK_KIND):
        path = folders.path_for(TASK_KIND, name)
        try:
            task = load_task(path)
        except (OSError, ValueError, KeyError, TypeError):
            continue  # A task file that can't be read is left alone.

        if task.layout_path == old_layout.resolve():
            save_task(replace(task, layout_path=new_layout.resolve()), path)
            changed.append(name)

    return changed
