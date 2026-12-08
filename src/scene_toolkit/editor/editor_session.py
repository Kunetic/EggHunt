"""Owns what the editor is editing: a layout, and maybe a task that uses it.

The editor can open a layout file on its own, or a task file; a task file brings
its layout along, and the editor then also shows the task's robot start spot and objects.
The session keeps every version so edits can be undone and redone.

Edits go to a preview, not to the real files: after every change the current version is
written to the preview files, which MuJoCo Studio watches to show each edit live.
The real files only change on Save. The session remembers the last saved version,
so it can tell whether there are unsaved changes (undoing back to it counts as saved).
"""

from dataclasses import dataclass, replace
from pathlib import Path

from scene_toolkit.editor.editor_files import (
    LAYOUT_KIND,
    TASK_KIND,
    EditorFolders,
    new_room,
    point_tasks_to,
)
from scene_toolkit.layout.layout_file import Layout, check_layout, load_layout, save_layout
from scene_toolkit.task.task_file import RobotStart, Task, check_task, is_task_file, load_task, save_task

MAX_HISTORY = 200


@dataclass(frozen=True)
class Document:
    """One version of everything being edited. The task is None when only a layout is open."""

    layout: Layout
    task: Task | None


class EditorSession:
    """The document being edited, its undo history, its preview and the files it's saved in."""

    def __init__(self, folders: EditorFolders, path: Path | None = None) -> None:
        """Open a layout file, or a task file together with its layout; without a path, start a new layout."""

        self.folders = folders
        folders.preview.mkdir(parents=True, exist_ok=True)
        if path is None:
            self.new_layout()
        else:
            self.open(path)

    # ---------- The open document ----------

    @property
    def document(self) -> Document:
        """The current version of the document."""

        return self.history[self.position]

    @property
    def layout(self) -> Layout:
        """The current version of the layout."""

        return self.document.layout

    @property
    def task(self) -> Task | None:
        """The current version of the task, or None when only a layout is open."""

        return self.document.task

    @property
    def kind(self) -> str:
        """Whether a task or only a layout is open."""

        return TASK_KIND if self.task else LAYOUT_KIND

    @property
    def path(self) -> Path | None:
        """The file the open document is saved in: the task's, or the layout's; None when it was never saved."""

        return self.task_path if self.task else self.layout_path

    @property
    def unsaved(self) -> bool:
        """Whether the document differs from its saved version, or was never saved."""

        return self.path is None or self.document != self.saved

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

        A layout that doesn't hold together is refused with a ValueError.
        Committing drops any undone versions, like undo in most programs.
        """

        check_document(document)

        # Add the new version after the current one and forget the oldest versions.
        del self.history[self.position + 1 :]
        self.history.append(document)
        del self.history[:-MAX_HISTORY]
        self.position = len(self.history) - 1

        self.write_preview()

    def undo(self) -> None:
        """Go back one version."""

        if self.can_undo:
            self.position -= 1
            self.write_preview()

    def redo(self) -> None:
        """Bring back the version that was last undone."""

        if self.can_redo:
            self.position += 1
            self.write_preview()

    # ---------- Files ----------

    def new_layout(self) -> None:
        """Start a new, unsaved layout with one empty room."""

        self.start(Document(new_room(), None), layout_path=None, task_path=None, saved=None)

    def new_task(self) -> None:
        """Start a new, unsaved task for the open layout, with the robot in the middle of it.

        The layout must have been saved, since the task file points to it.
        """

        if self.layout_path is None:
            raise ValueError("Save the layout before making a task for it")

        nodes = self.layout.nodes.values()
        middle_x = (min(node.x for node in nodes) + max(node.x for node in nodes)) / 2
        middle_y = (min(node.y for node in nodes) + max(node.y for node in nodes)) / 2
        task = Task(self.layout_path, RobotStart(round(middle_x, 1), round(middle_y, 1), 0.0), [])

        self.start(Document(self.layout, task), layout_path=self.layout_path, task_path=None, saved=None)

    def open(self, path: Path) -> None:
        """Open a layout file, or a task file together with its layout."""

        path = path.resolve()
        task = load_task(path) if is_task_file(path) else None
        layout_path = task.layout_path if task else path
        document = Document(load_layout(layout_path), task)
        check_document(document)

        self.start(document, layout_path=layout_path, task_path=path if task else None, saved=document)

    def open_named(self, kind: str, name: str) -> None:
        """Open the layout or task file with this name from its folder."""

        path = self.folders.path_for(kind, name)
        if not path.is_file():
            raise ValueError(f"There is no {kind} named {name}")

        self.open(path)

    def save(self) -> None:
        """Write the document to its files: the layout, and the task when one is open."""

        if self.path is None:
            raise ValueError("Use Save as to give it a name first")

        self.write_files(self.layout_path, self.task_path)

    def save_as(self, name: str) -> None:
        """Save the document under a new name in its folder; a task keeps using its layout's file."""

        path = self.folders.path_for(self.kind, name)
        if path.exists():
            raise ValueError(f"A {self.kind} named {name} already exists")

        if self.task:
            self.write_files(self.layout_path, path)
        else:
            self.write_files(path, None)

    def rename(self, name: str) -> list[str]:
        """Give the open file a new name; return the tasks that were changed to use a renamed layout.

        Only the file on disk is renamed; unsaved changes stay unsaved.
        """

        if self.path is None:
            raise ValueError("Use Save as to give it a name first")

        old_path = self.path
        new_path = self.folders.path_for(self.kind, name)
        if new_path.exists():
            raise ValueError(f"A {self.kind} named {name} already exists")

        old_path.rename(new_path)
        if self.task:
            self.task_path = new_path
            return []

        self.layout_path = new_path
        return point_tasks_to(self.folders, old_path, new_path)

    # ---------- Helpers ----------

    def start(
        self, document: Document, layout_path: Path | None, task_path: Path | None, saved: Document | None
    ) -> None:
        """Begin editing a document with a fresh undo history."""

        self.history = [document]
        self.position = 0
        self.layout_path = layout_path
        self.task_path = task_path
        self.saved = saved
        self.write_preview()

    def write_files(self, layout_path: Path, task_path: Path | None) -> None:
        """Save the layout, and the task when one is open, and remember this version as saved."""

        save_layout(self.layout, layout_path)
        if self.task:
            save_task(self.task, task_path)

        self.layout_path = layout_path
        self.task_path = task_path
        self.saved = self.document

    def write_preview(self) -> None:
        """Write the current version to the preview files that Studio watches.

        An open task's preview points to the layout's preview, so unsaved layout edits show too.
        The layout is written first, so the scene is never rebuilt from a task pointing to an old layout.
        """

        save_layout(self.layout, self.folders.preview_layout)
        if self.task:
            save_task(replace(self.task, layout_path=self.folders.preview_layout), self.folders.preview_main)
        else:
            save_layout(self.layout, self.folders.preview_main)


def check_document(document: Document) -> None:
    """Raise a ValueError when the layout doesn't hold together or the task doesn't fit it."""

    check_layout(document.layout)
    if document.task:
        check_task(document.task, document.layout)
