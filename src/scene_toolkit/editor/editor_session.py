"""Owns what the editor is editing: an environment and all the tasks that take place in it.

An environment is edited in layers. The environment layer holds the walls, doors, windows
and furniture; each task is a layer on top, with where the robot starts and the task's objects.
One task at a time is shown; the active layer is the one being edited, the other is locked.
Which task is shown and which layer is active are view settings, not edits: undo leaves them alone.
Making, renaming and deleting tasks are edits, so they can be undone.

Edits go to a preview, not to the real files: after every change the environment and the
shown task are written to a preview environment, which MuJoCo Studio watches to show each edit live.
The real files only change on Save. The session remembers the last saved version,
so it can tell whether there are unsaved changes (undoing back to it counts as saved).
"""

import shutil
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
    def unsaved(self) -> bool:
        """Whether the document differs from its saved version, or was never saved."""

        return self.folder is None or self.document != self.saved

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
        """Add a task with the robot in the middle of the environment and no objects, and edit it."""

        self.check_free_task_name(name)
        nodes = self.layout.nodes.values()
        middle_x = (min(node.x for node in nodes) + max(node.x for node in nodes)) / 2 if nodes else 0.0
        middle_y = (min(node.y for node in nodes) + max(node.y for node in nodes)) / 2 if nodes else 0.0

        task = Task(RobotStart(round(middle_x, 1), round(middle_y, 1), 0.0), [])
        self.commit(self.document.with_task(name, task))
        self.show_task(name)

    def rename_task(self, name: str, new_name: str) -> None:
        """Give a task a new name; its file is renamed on Save."""

        if name not in self.document.tasks:
            raise ValueError(f"There is no task {name}")
        self.check_free_task_name(new_name)

        # Keep the tasks in their order, with the renamed one in its old place.
        tasks = {new_name if key == name else key: task for key, task in self.document.tasks.items()}
        was_shown, layer = self.shown_task == name, self.layer
        self.commit(replace(self.document, tasks=tasks))
        if was_shown:
            self.show_task(new_name)
            self.layer = layer

    def delete_task(self, name: str) -> None:
        """Delete a task; its file is removed on Save."""

        if name not in self.document.tasks:
            raise ValueError(f"There is no task {name}")

        tasks = {key: task for key, task in self.document.tasks.items() if key != name}
        self.commit(replace(self.document, tasks=tasks))

    def check_free_task_name(self, name: str) -> None:
        """Raise a ValueError when a name can't be used for a new or renamed task."""

        check_name(name)
        if name in self.document.tasks or name in self.broken_tasks:
            raise ValueError(f"There is already a task named {name}")

    # ---------- Files ----------

    def new_environment(self) -> None:
        """Start a new, unsaved environment with one empty room and no tasks."""

        self.start(Document(new_room(), {}), folder=None, saved=None, broken={}, shown=None)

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
        self.start(document, folder=folder, saved=document, broken=broken, shown=shown if shown in tasks else None)

    def open_named(self, name: str) -> None:
        """Open the environment with this name."""

        folder = self.folders.environment_folder(name)
        if not environment_file(folder).is_file():
            raise ValueError(f"There is no environment named {name}")

        self.open(folder)

    def save(self) -> None:
        """Write the environment and its tasks to its folder."""

        if self.folder is None:
            raise ValueError("Use Save as to give it a name first")

        self.write_folder(self.folder)

    def save_as(self, name: str) -> None:
        """Save the environment and its tasks in a new folder, and go on editing that one.

        Task files that couldn't be read are copied along as they are.
        """

        folder = self.folders.environment_folder(name)
        if folder.exists():
            raise ValueError(f"An environment named {name} already exists")

        for broken in self.broken_tasks:
            task_file(folder, broken).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(task_file(self.folder, broken), task_file(folder, broken))
        self.write_folder(folder)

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
        self, document: Document, folder: Path | None, saved: Document | None, broken: dict[str, str], shown: str | None
    ) -> None:
        """Begin editing a document with a fresh undo history."""

        self.history = [document]
        self.position = 0
        self.folder = folder
        self.saved = saved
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
        """Write the environment and its tasks to a folder; task files of deleted tasks are removed."""

        for name, task in self.document.tasks.items():
            task_file(folder, name).parent.mkdir(parents=True, exist_ok=True)
            save_task(task, task_file(folder, name))
        for name in task_names(folder):
            if name not in self.document.tasks and name not in self.broken_tasks:
                task_file(folder, name).unlink()

        folder.mkdir(parents=True, exist_ok=True)
        save_layout(self.layout, environment_file(folder))
        self.folder = folder
        self.saved = self.document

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
