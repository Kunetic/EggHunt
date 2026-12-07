"""Reads layout files.

A layout file describes one apartment seen from above.
It lists wall corners (nodes), the walls between them, doors and windows in those walls,
furniture, and where the robot starts.
Walls share nodes, so moving one corner moves every wall connected to it.
The scene builder turns a layout into a MuJoCo scene.
All lengths are in meters and all rotations in degrees.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

LAYOUT_VERSION = 1


@dataclass(frozen=True)
class Node:
    """A wall corner or wall end that walls can share."""

    id: str
    x: float
    y: float


@dataclass(frozen=True)
class Wall:
    """A straight wall running from one node to another."""

    id: str
    start: str
    end: str
    thickness: float
    height: float


@dataclass(frozen=True)
class Opening:
    """A door or window cut out of a wall.

    Offset is the distance from the wall's start node to the near edge of the opening.
    Sill is the height of the bottom of the opening above the floor.
    """

    id: str
    type: str
    wall: str
    offset: float
    width: float
    height: float
    sill: float


@dataclass(frozen=True)
class Furniture:
    """A piece of furniture standing on the floor.

    Position is the center of the piece. Size is width, depth and height.
    """

    id: str
    type: str
    x: float
    y: float
    rotation: float
    size: tuple[float, float, float]


@dataclass(frozen=True)
class RobotStart:
    """Where the robot stands and which way it faces when the scene starts."""

    x: float
    y: float
    rotation: float


@dataclass(frozen=True)
class Layout:
    """Everything in one apartment layout."""

    nodes: dict[str, Node]
    walls: list[Wall]
    openings: list[Opening]
    furniture: list[Furniture]
    robot_start: RobotStart

    def wall_ends(self, wall: Wall) -> tuple[Node, Node]:
        """Return the start and end node of a wall."""

        return self.nodes[wall.start], self.nodes[wall.end]

    def wall_length(self, wall: Wall) -> float:
        """Return the length of a wall, measured between its two nodes."""

        start, end = self.wall_ends(wall)

        return math.hypot(end.x - start.x, end.y - start.y)

    def openings_in(self, wall: Wall) -> list[Opening]:
        """Return the doors and windows that sit in a wall."""

        return [opening for opening in self.openings if opening.wall == wall.id]


def load_layout(path: Path) -> Layout:
    """Read a layout file and check that it makes sense."""

    # Read the file and make sure we understand its format version.
    data = json.loads(path.read_text())
    if data.get("version") != LAYOUT_VERSION:
        raise ValueError(f"{path}: expected layout version {LAYOUT_VERSION}, got {data.get('version')}")

    # Turn the plain JSON into layout objects.
    layout = Layout(
        nodes={node["id"]: Node(**node) for node in data["nodes"]},
        walls=[Wall(**wall) for wall in data["walls"]],
        openings=[Opening(**opening) for opening in data.get("openings", [])],
        furniture=[Furniture(**{**piece, "size": tuple(piece["size"])}) for piece in data.get("furniture", [])],
        robot_start=RobotStart(**data["robot_start"]),
    )

    check_layout(layout)

    return layout


def check_layout(layout: Layout) -> None:
    """Raise a ValueError when the layout refers to missing parts or does not fit together."""

    check_unique_ids(layout)
    check_walls(layout)
    check_openings(layout)


def check_unique_ids(layout: Layout) -> None:
    """Make sure no two items in the layout share an id."""

    ids = [*layout.nodes]
    ids += [item.id for item in [*layout.walls, *layout.openings, *layout.furniture]]

    duplicates = sorted({item_id for item_id in ids if ids.count(item_id) > 1})
    if duplicates:
        raise ValueError(f"Duplicate ids in layout: {duplicates}")


def check_walls(layout: Layout) -> None:
    """Make sure every wall connects two different, existing nodes."""

    for wall in layout.walls:
        for node_id in (wall.start, wall.end):
            if node_id not in layout.nodes:
                raise ValueError(f"Wall {wall.id} uses unknown node {node_id}")

        if layout.wall_length(wall) == 0:
            raise ValueError(f"Wall {wall.id} has zero length")


def check_openings(layout: Layout) -> None:
    """Make sure every door and window fits inside its wall without overlapping another one."""

    walls = {wall.id: wall for wall in layout.walls}
    for opening in layout.openings:
        wall = walls.get(opening.wall)
        if wall is None:
            raise ValueError(f"Opening {opening.id} uses unknown wall {opening.wall}")

        # The opening must stay within the wall's length and height.
        fits_along = opening.offset >= 0 and opening.offset + opening.width <= layout.wall_length(wall)
        fits_up = opening.sill >= 0 and opening.sill + opening.height <= wall.height
        if not (fits_along and fits_up):
            raise ValueError(f"Opening {opening.id} does not fit inside wall {wall.id}")

    # Openings in the same wall must not overlap along the wall.
    for wall in layout.walls:
        openings = sorted(layout.openings_in(wall), key=lambda opening: opening.offset)
        for first, second in zip(openings, openings[1:]):
            if first.offset + first.width > second.offset:
                raise ValueError(f"Openings {first.id} and {second.id} overlap in wall {wall.id}")
