"""Where the layout editor finds environments and writes its preview, and what a new environment holds.

The editor works on a preview copy, so the real files only change on Save.
The project says which folders to use, so the editor isn't tied to one project's folder layout.
"""

from dataclasses import dataclass
from pathlib import Path

from scene_toolkit.environment.environment_folder import NAME_PATTERN, check_name, is_environment
from scene_toolkit.layout.layout_file import Layout, Node, Wall

# A new environment starts as one empty room of this size, in meters, with walls like these.
NEW_ROOM_SIZE = (4.0, 5.0)
NEW_WALL_THICKNESS = 0.1
NEW_WALL_HEIGHT = 2.5

PREVIEW_TASK = "preview"  # The name the shown task gets in the preview environment.


@dataclass(frozen=True)
class EditorFolders:
    """Where environment folders are kept, and the folder the editor writes its preview environment to."""

    environments: Path
    preview: Path

    def environment_folder(self, name: str) -> Path:
        """Return where the environment with this name is kept; refuse names that aren't plain."""

        return (self.environments / check_name(name)).resolve()

    def environment_names(self) -> list[str]:
        """Return the names of the environments, sorted."""

        folders = self.environments.glob("*/")

        return sorted(
            folder.name for folder in folders if NAME_PATTERN.fullmatch(folder.name) and is_environment(folder)
        )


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
