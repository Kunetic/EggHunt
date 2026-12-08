"""Owns what the editor is editing: a layout, and maybe a task that uses it.

The editor can open a layout file on its own, or a task file; a task file brings
its layout along, and the editor then also shows the task's robot start spot.
The session keeps every version so edits can be undone and redone,
and it saves the current version after every change.
Saving right away is what lets MuJoCo Studio show each edit live.
"""

from dataclasses import dataclass
from pathlib import Path

from scene_toolkit.layout.layout_file import Layout, check_layout, load_layout, save_layout
from scene_toolkit.task.task_file import Task, check_task, is_task_file, load_task, save_task

MAX_HISTORY = 200


@dataclass(frozen=True)
class Document:
    """One version of everything being edited. The task is None when only a layout is open."""

    layout: Layout
    task: Task | None


class EditorSession:
    """The document being edited, its undo history, and the files it lives in."""

    def __init__(self, path: Path) -> None:
        """Open a layout file, or a task file together with its layout."""

        task = load_task(path) if is_task_file(path) else None
        self.task_path = path if task else None
        self.layout_path = task.layout_path if task else path
        self.history = [Document(load_layout(self.layout_path), task)]
        self.position = 0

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
    def can_undo(self) -> bool:
        """Whether there is an older version to go back to."""

        return self.position > 0

    @property
    def can_redo(self) -> bool:
        """Whether an undone version can be brought back."""

        return self.position < len(self.history) - 1

    def commit(self, document: Document) -> None:
        """Make an edited document the current version and save it.

        A layout that doesn't hold together is refused with a ValueError.
        Committing drops any undone versions, like undo in most programs.
        """

        check_layout(document.layout)
        if document.task:
            check_task(document.task, document.layout)

        # Add the new version after the current one and forget the oldest versions.
        del self.history[self.position + 1 :]
        self.history.append(document)
        del self.history[:-MAX_HISTORY]
        self.position = len(self.history) - 1

        self.save()

    def undo(self) -> None:
        """Go back one version and save it."""

        if self.can_undo:
            self.position -= 1
            self.save()

    def redo(self) -> None:
        """Bring back the version that was last undone and save it."""

        if self.can_redo:
            self.position += 1
            self.save()

    def save(self) -> None:
        """Write the current version to its files."""

        save_layout(self.layout, self.layout_path)
        if self.task_path:
            save_task(self.task, self.task_path)
