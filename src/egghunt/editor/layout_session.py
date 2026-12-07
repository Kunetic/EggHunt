"""Owns the layout being edited.

The session keeps every version of the layout so edits can be undone and redone,
and it saves the current version to the layout file after every change.
Saving right away is what lets MuJoCo Studio show each edit live.
"""

from pathlib import Path

from egghunt.layout.layout_file import Layout, check_layout, load_layout, save_layout

MAX_HISTORY = 200


class LayoutSession:
    """The layout being edited, its undo history, and the file it lives in."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.history = [load_layout(path)]
        self.position = 0

    @property
    def layout(self) -> Layout:
        """The current version of the layout."""

        return self.history[self.position]

    @property
    def can_undo(self) -> bool:
        """Whether there is an older version to go back to."""

        return self.position > 0

    @property
    def can_redo(self) -> bool:
        """Whether an undone version can be brought back."""

        return self.position < len(self.history) - 1

    def commit(self, layout: Layout) -> None:
        """Make an edited layout the current version and save it.

        A layout that doesn't hold together is refused with a ValueError.
        Committing drops any undone versions, like undo in most programs.
        """

        check_layout(layout)

        # Add the new version after the current one and forget the oldest versions.
        del self.history[self.position + 1 :]
        self.history.append(layout)
        del self.history[:-MAX_HISTORY]
        self.position = len(self.history) - 1

        save_layout(layout, self.path)

    def undo(self) -> None:
        """Go back one version and save it."""

        if self.can_undo:
            self.position -= 1
            save_layout(self.layout, self.path)

    def redo(self) -> None:
        """Bring back the version that was last undone and save it."""

        if self.can_redo:
            self.position += 1
            save_layout(self.layout, self.path)
