"""Owns what the editor is editing: an environment and all the tasks that take place in it.

An environment is edited in layers. The environment layer holds the walls, doors, windows
and furniture; each task is a layer on top, with where the robot starts and the task's objects.
One task at a time is shown; the active layer is the one being edited, the other is locked.
Which task is shown and which layer is active are view settings, not edits: undo leaves them alone.

Edits go to a preview, not to the real files: after every change the environment and the
shown task are written to a preview environment, which MuJoCo Studio watches to show each edit live.
Each layer is saved on its own: the environment to environment.json, a task to its own file.
The session remembers what's in each file, so it can tell which layers have unsaved changes
(undoing back to the saved version counts as saved). Saving one layer can need another saved too:
a task whose egg rests on a new table needs the environment with that table, and an environment
that lost a table needs the tasks that used it. Save tells which ones, and saves them all once confirmed.
Making, renaming and deleting a task act on its file straight away, so undo doesn't take them back.
"""

import shutil
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from scene_toolkit.editor.editor_files import PREVIEW_TASK, EditorFolders, new_room
from scene_toolkit.environment.environment_folder import (
    check_name,
    environment_file,
    find_environment,
    task_file,
    task_names,
)
from scene_toolkit.layout.layout_file import Layout, check_layout, load_layout, save_layout
from scene_toolkit.task.task_file import RobotStart, Task, check_task, load_task, save_task

MAX_HISTORY = 200
ENVIRONMENT_LAYER = "environment"
TASK_LAYER = "task"


@dataclass(frozen=True)
class Document:
    """One version of everything being edited: the environment's layout and its tasks, by name."""

    layout: Layout
    tasks: dict[str, Task]

    def with_task(self, name: str, task: Task) -> "Document":
        """Return the document with one task swapped for a changed version."""

        return replace(self, tasks={**self.tasks, name: task})


class EditorSession:
    """The environment being edited, its undo history, its preview, and the folder it's saved in."""

    def __init__(self, folders: EditorFolders, path: Path | None = None) -> None:
        """Open an environment (its folder, its environment.json or one of its tasks); without a path, start a new one."""

        self.folders = folders
        if path is None:
            self.new_environment()
        else:
            self.open(path)

    # ---------- The open document ----------

    @property
    def document(self) -> Document:
        """The current version of the document."""

        return self.history[self.position]

    @property
    def layout(self) -> Layout:
        """The current version of the environment's layout."""

        return self.document.layout

    @property
    def task(self) -> Task | None:
        """The shown task, or None when the environment is shown on its own."""

        return self.document.tasks.get(self.shown_task) if self.shown_task else None

    @property
    def editing_task(self) -> str | None:
        """The task being edited, or None while the environment layer is active."""

        return self.shown_task if self.layer == TASK_LAYER else None

    @property
    def name(self) -> str | None:
        """The environment's name, or None when it was never saved."""

        return self.folder.name if self.folder else None

    @property
    def environment_unsaved(self) -> bool:
        """Whether the environment's layout differs from its file, or was never saved."""

        return self.folder is None or self.layout != self.saved_layout

    @property
    def unsaved_tasks(self) -> list[str]:
        """The names of the tasks that differ from their files."""

        return [name for name, task in self.document.tasks.items() if self.saved_tasks.get(name) != task]

    @property
    def unsaved(self) -> bool:
        """Whether any layer has unsaved changes."""

        return self.environment_unsaved or bool(self.unsaved_tasks)

    @property
    def can_undo(self) -> bool:
        """Whether there is an older version to go back to."""

        return self.position > 0

    @property
    def can_redo(self) -> bool:
        """Whether an undone version can be brought back."""

        return self.position < len(self.history) - 1

    # ---------- Editing ----------

    def commit(self, document: Document) -> None:
        """Make an edited document the current version and show it in the preview.

        A layout that doesn't hold together, or a task that doesn't fit it, is refused with a ValueError.
        Committing drops any undone versions, like undo in most programs.
        """

        check_document(document)

        # Add the new version after the current one and forget the oldest versions.
        del self.history[self.position + 1 :]
        self.history.append(document)
        del self.history[:-MAX_HISTORY]
        self.position = len(self.history) - 1

        self.after_change()

    def undo(self) -> None:
        """Go back one version."""

        if self.can_undo:
            self.position -= 1
            self.after_change()

    def redo(self) -> None:
        """Bring back the version that was last undone."""

        if self.can_redo:
            self.position += 1
            self.after_change()

    # ---------- Layers and tasks ----------

    def show_task(self, name: str | None) -> None:
        """Show a task, and edit it; None shows the environment on its own and edits that."""

        if name is not None and name not in self.document.tasks:
            reason = self.broken_tasks.get(name)
            raise ValueError(f"Task {name} can't be opened: {reason}" if reason else f"There is no task {name}")

        self.shown_task = name
        self.layer = TASK_LAYER if name else ENVIRONMENT_LAYER
        self.write_preview()

    def set_layer(self, layer: str) -> None:
        """Edit the environment, or the shown task."""

        if layer not in (ENVIRONMENT_LAYER, TASK_LAYER):
            raise ValueError(f"Unknown layer {layer}")
        if layer == TASK_LAYER and self.task is None:
            raise ValueError("Pick a task to edit first")

        self.layer = layer

    def new_task(self, name: str) -> None:
        """Add a task with the robot in the middle of the environment and no objects, save its file, and edit it."""

        self.check_free_task_name(name)
        folder = self.require_folder()
        nodes = self.layout.nodes.values()
        middle_x = (min(node.x for node in nodes) + max(node.x for node in nodes)) / 2 if nodes else 0.0
        middle_y = (min(node.y for node in nodes) + max(node.y for node in nodes)) / 2 if nodes else 0.0

        # A task with only a robot fits every version of the environment, so every version in the history gets it.
        task = Task(RobotStart(round(middle_x, 1), round(middle_y, 1), 0.0), [])
        self.rewrite_history(lambda document: document.with_task(name, task))
        self.write_task(folder, name, task)
        self.show_task(name)

    def rename_task(self, name: str, new_name: str) -> None:
        """Give a task a new name, and rename its file, if it has one."""

        if name not in self.document.tasks:
            raise ValueError(f"There is no task {name}")
        self.check_free_task_name(new_name)
        folder = self.require_folder()

        def renamed(document: Document) -> Document:
            # Keep the tasks in their order, with the renamed one in its old place.
            tasks = {new_name if key == name else key: task for key, task in document.tasks.items()}
            return replace(document, tasks=tasks)

        if name in self.saved_tasks:
            task_file(folder, name).rename(task_file(folder, new_name))
            self.saved_tasks = {new_name if key == name else key: task for key, task in self.saved_tasks.items()}

        was_shown, layer = self.shown_task == name, self.layer
        self.rewrite_history(renamed)
        if was_shown:
            self.show_task(new_name)
            self.layer = layer

    def delete_task(self, name: str) -> None:
        """Delete a task and its file."""

        if name not in self.document.tasks:
            raise ValueError(f"There is no task {name}")
        folder = self.require_folder()

        task_file(folder, name).unlink(missing_ok=True)
        self.saved_tasks.pop(name, None)
        self.rewrite_history(
            lambda document: replace(document, tasks={key: task for key, task in document.tasks.items() if key != name})
        )

    def check_free_task_name(self, name: str) -> None:
        """Raise a ValueError when a name can't be used for a new or renamed task."""

        check_name(name)
        if name in self.document.tasks or name in self.broken_tasks:
            raise ValueError(f"There is already a task named {name}")

    # ---------- Files ----------

    def new_environment(self) -> None:
        """Start a new, unsaved environment with one empty room and no tasks."""

        self.start(Document(new_room(), {}), folder=None, saved=False, broken={}, shown=None)

    def open(self, path: Path) -> None:
        """Open an environment from its folder, its environment.json or one of its task files.

        Opening a task file shows that task. Tasks that can't be read, or don't fit the environment,
        are left out and listed with the reason, so one broken task doesn't keep the rest from opening.
        """

        folder, shown = find_environment(path)
        layout = load_layout(environment_file(folder))
        check_layout(layout)

        tasks, broken = {}, {}
        for name in task_names(folder):
            try:
                task = load_task(task_file(folder, name))
                check_task(task, layout)
                tasks[name] = task
            except (OSError, ValueError, KeyError, TypeError) as error:
                broken[name] = str(error)

        document = Document(layout, tasks)
        self.start(document, folder=folder, saved=True, broken=broken, shown=shown if shown in tasks else None)

    def open_named(self, name: str) -> None:
        """Open the environment with this name."""

        folder = self.folders.environment_folder(name)
        if not environment_file(folder).is_file():
            raise ValueError(f"There is no environment named {name}")

        self.open(folder)

    def save(self, environment: bool, tasks: list[str], confirmed: bool = False) -> dict:
        """Save the environment, some tasks, or both, each to its own file.

        When those need other layers saved too (see layers_to_save), nothing is saved unless confirmed:
        what else is needed is returned instead, as {"also": {"environment": bool, "tasks": [names]}}.
        Returns an empty dict once saved.
        """

        folder = self.require_folder()
        unknown = sorted(set(tasks) - set(self.document.tasks))
        if unknown:
            raise ValueError(f"There is no task {', '.join(unknown)}")

        with_environment, names = self.layers_to_save(environment, set(tasks))
        also = {"environment": with_environment and not environment, "tasks": sorted(names - set(tasks))}
        if (also["environment"] or also["tasks"]) and not confirmed:
            return {"also": also}

        for name in sorted(names):
            self.write_task(folder, name, self.document.tasks[name])
        if with_environment:
            save_layout(self.layout, environment_file(folder))
            self.saved_layout = self.layout

        return {}

    def layers_to_save(self, environment: bool, tasks: set[str]) -> tuple[bool, set[str]]:
        """Return the layers that must be saved together with the ones asked for, so every file still fits.

        A task saved without the environment must fit the environment's file; an environment saved without
        a task must still fit that task's file. Each layer added can need more, until nothing changes.
        """

        names = set(tasks)
        changed = True
        while changed:
            changed = False
            if not environment and any(not fits(self.document.tasks[name], self.saved_layout) for name in names):
                environment = changed = True
            if environment:
                for name, saved in self.saved_tasks.items():
                    if name not in names and name in self.document.tasks and not fits(saved, self.layout):
                        names.add(name)
                        changed = True

        return environment, names

    def save_as(self, name: str) -> None:
        """Save the environment and all its tasks in a new folder, and go on editing that one.

        Task files that couldn't be read are copied along as they are.
        """

        folder = self.folders.environment_folder(name)
        if folder.exists():
            raise ValueError(f"An environment named {name} already exists")

        for broken in self.broken_tasks:
            task_file(folder, broken).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(task_file(self.folder, broken), task_file(folder, broken))
        self.write_folder(folder)

    def save_task_as(self, name: str, new_name: str) -> dict:
        """Save a task as it is now under a new name, and go on editing that one.

        The task under its old name goes back to what its file holds (or is dropped, if it never had one).
        Like Save, it returns what else must be saved first when the task doesn't fit the environment's file.
        The undo history starts over, since its old versions don't know the new task.
        """

        if name not in self.document.tasks:
            raise ValueError(f"There is no task {name}")
        self.check_free_task_name(new_name)
        folder = self.require_folder()

        task = self.document.tasks[name]
        if not fits(task, self.saved_layout):
            return {"also": {"environment": True, "tasks": []}}

        tasks = {key: value for key, value in self.document.tasks.items() if key != name}
        if name in self.saved_tasks:
            tasks[name] = self.saved_tasks[name]
        tasks[new_name] = task
        self.write_task(folder, new_name, task)

        layer = self.layer
        self.history = [replace(self.document, tasks=tasks)]
        self.position = 0
        self.show_task(new_name)
        self.layer = layer

        return {}

    def rename(self, name: str) -> None:
        """Give the environment a new name by renaming its folder; unsaved changes stay unsaved."""

        if self.folder is None:
            raise ValueError("Use Save as to give it a name first")

        new_folder = self.folders.environment_folder(name)
        if new_folder.exists():
            raise ValueError(f"An environment named {name} already exists")

        self.folder.rename(new_folder)
        self.folder = new_folder

    # ---------- Helpers ----------

    def start(
        self, document: Document, folder: Path | None, saved: bool, broken: dict[str, str], shown: str | None
    ) -> None:
        """Begin editing a document with a fresh undo history; saved tells whether it's what the files hold."""

        self.history = [document]
        self.position = 0
        self.folder = folder
        self.saved_layout = document.layout if saved else None
        self.saved_tasks = dict(document.tasks) if saved else {}
        self.broken_tasks = broken
        self.shown_task = None
        self.layer = ENVIRONMENT_LAYER
        self.show_task(shown)

    def after_change(self) -> None:
        """After an edit, undo or redo: stop showing a task that's gone, and update the preview."""

        if self.shown_task not in self.document.tasks:
            self.shown_task = None
            self.layer = ENVIRONMENT_LAYER

        self.write_preview()

    def write_folder(self, folder: Path) -> None:
        """Write the environment and all its tasks to a folder, and go on with that folder."""

        self.saved_tasks = {}
        for name, task in self.document.tasks.items():
            self.write_task(folder, name, task)

        folder.mkdir(parents=True, exist_ok=True)
        save_layout(self.layout, environment_file(folder))
        self.folder = folder
        self.saved_layout = self.layout

    def write_task(self, folder: Path, name: str, task: Task) -> None:
        """Write one task's file, and remember it as saved."""

        task_file(folder, name).parent.mkdir(parents=True, exist_ok=True)
        save_task(task, task_file(folder, name))
        self.saved_tasks[name] = task

    def require_folder(self) -> Path:
        """Return the environment's folder, or raise when it was never saved."""

        if self.folder is None:
            raise ValueError("Use Save environment as… first, to give the environment a name")

        return self.folder

    def rewrite_history(self, change: Callable[[Document], Document]) -> None:
        """Change every version in the undo history the same way, for changes undo shouldn't take back."""

        self.history = [change(document) for document in self.history]
        self.after_change()

    def write_preview(self) -> None:
        """Write the environment and the shown task to the preview environment that Studio watches.

        The task is written (or removed) first and the environment last, because Studio
        notices a task that appears or disappears only when a file it already watches changes.
        """

        preview_task = task_file(self.folders.preview, PREVIEW_TASK)
        preview_task.parent.mkdir(parents=True, exist_ok=True)
        if self.task:
            save_task(self.task, preview_task)
        else:
            preview_task.unlink(missing_ok=True)

        save_layout(self.layout, environment_file(self.folders.preview))


def check_document(document: Document) -> None:
    """Raise a ValueError when the layout doesn't hold together or a task doesn't fit it."""

    check_layout(document.layout)
    for name, task in document.tasks.items():
        try:
            check_task(task, document.layout)
        except ValueError as error:
            raise ValueError(f"Task {name}: {error}") from None


def fits(task: Task, layout: Layout | None) -> bool:
    """Tell whether a task fits a layout: its objects use ids the layout doesn't, and rest on things it has."""

    if layout is None:
        return False
    try:
        check_task(task, layout)
    except ValueError:
        return False

    return True
