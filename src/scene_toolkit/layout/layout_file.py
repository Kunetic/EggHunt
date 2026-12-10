"""Reads layout files.

A layout file describes one apartment seen from above.
It lists wall corners (nodes), the walls between them, doors and windows in those walls,
the objects in it, like furniture (see placed_objects.py), and volumes that get filled with objects
by chance (see volumes.py), with the seed that picks them.
A generated layout also lists its rooms: each room's kind, like "kitchen", and the rectangles its floor is made of,
so a scene can finish each room's floor and walls to suit it. Hand-made layouts may have none.
What happens in the apartment, like where the robot starts, is in a task file.
Walls share nodes, so moving one corner moves every wall connected to it.
The scene builder turns a layout into a MuJoCo scene.
All lengths are in meters and all rotations in degrees.
"""

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

from scene_toolkit.json_files import save_json
from scene_toolkit.layout.placed_objects import ObjectAnchor, PlacedObject, WallAnchor, object_from_dict, object_to_dict
from scene_toolkit.layout.volumes import Volume, check_volume, volume_from_dict, volume_to_dict

LAYOUT_VERSION = 3
DEFAULT_CEILING_HEIGHT = 2.5  # Meters, for a layout without walls.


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


# A door's type: no leaf, or a leaf that's left- or right-handed. Facing the door from the side it opens toward,
# a left-handed door has its hinges on the left.
LEAVES = ("none", "left_handed", "right_handed")
SWINGS = ("left", "right")  # The side of the wall a door's leaf opens to.
DOOR_STATES = ("closed", "ajar", "open")  # How a door's leaf is when a scene starts; a closed door is latched.


@dataclass(frozen=True)
class Opening:
    """A door or window cut out of a wall.

    Offset is the distance from the wall's start node to the near edge of the opening.
    Sill is the height of the bottom of the opening above the floor.
    A door can have a leaf (see LEAVES, SWINGS and DOOR_STATES); a window never has one.
    """

    id: str
    type: str
    wall: str
    offset: float
    width: float
    height: float
    sill: float
    leaf: str = "none"
    swing: str = "left"
    initial_state: str = "closed"

    @property
    def hinged_at_start(self) -> bool:
        """Tell whether a door's hinges are at the side of the opening nearer its wall's start.

        Facing a door that opens to the wall's left side, the wall's end is on the left, so a
        left-handed door there is hinged at the end; to the right side, it's the other way round.
        """

        return (self.leaf == "left_handed") == (self.swing == "right")


@dataclass(frozen=True)
class Room:
    """A room: its kind, like "bedroom", and the rectangles its floor is made of, each lowest x, y, highest x, y."""

    id: str
    kind: str
    parts: list[tuple[float, float, float, float]]

    def contains(self, x: float, y: float) -> bool:
        """Tell whether a point lies on the room's floor."""

        return any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in self.parts)


@dataclass(frozen=True)
class Layout:
    """Everything in one apartment layout."""

    nodes: dict[str, Node]
    walls: list[Wall]
    openings: list[Opening]
    objects: list[PlacedObject]
    volumes: list[Volume] = field(default_factory=list)
    seed: int = 0
    rooms: list[Room] = field(default_factory=list)

    def wall_ends(self, wall: Wall) -> tuple[Node, Node]:
        """Return the start and end node of a wall."""

        return self.nodes[wall.start], self.nodes[wall.end]

    @property
    def ceiling_height(self) -> float:
        """Return the ceiling's height: the top of the tallest wall, or a usual room height without walls."""

        return max((wall.height for wall in self.walls), default=DEFAULT_CEILING_HEIGHT)

    def wall_length(self, wall: Wall) -> float:
        """Return the length of a wall, measured between its two nodes."""

        start, end = self.wall_ends(wall)

        return math.hypot(end.x - start.x, end.y - start.y)

    def openings_in(self, wall: Wall) -> list[Opening]:
        """Return the doors and windows that sit in a wall."""

        return [opening for opening in self.openings if opening.wall == wall.id]

    def walls_at(self, node_id: str) -> list[Wall]:
        """Return the walls that start or end at a node."""

        return [wall for wall in self.walls if node_id in (wall.start, wall.end)]

    def new_id(self, prefix: str) -> str:
        """Return an unused id made of a prefix and a number, like "w7"."""

        used = {*self.nodes, *(item.id for item in [*self.walls, *self.openings, *self.objects, *self.volumes])}
        number = 1
        while f"{prefix}{number}" in used:
            number += 1

        return f"{prefix}{number}"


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
        objects=[object_from_dict(item) for item in data.get("objects", [])],
        volumes=[volume_from_dict(volume) for volume in data.get("volumes", [])],
        seed=data.get("seed", 0),
        rooms=[
            Room(room["id"], room["kind"], [tuple(part) for part in room["parts"]]) for room in data.get("rooms", [])
        ],
    )

    check_layout(layout)

    return layout


def layout_to_dict(layout: Layout) -> dict:
    """Turn a layout into plain data in the same shape as a layout file."""

    return {
        "version": LAYOUT_VERSION,
        "nodes": [asdict(node) for node in layout.nodes.values()],
        "walls": [asdict(wall) for wall in layout.walls],
        "openings": [asdict(opening) for opening in layout.openings],
        "objects": [object_to_dict(item) for item in layout.objects],
        "volumes": [volume_to_dict(volume) for volume in layout.volumes],
        "seed": layout.seed,
        "rooms": [asdict(room) for room in layout.rooms],
    }


def save_layout(layout: Layout, path: Path) -> None:
    """Write a layout to a file, safely for programs watching it."""

    save_json(layout_to_dict(layout), path)


def check_layout(layout: Layout) -> None:
    """Raise a ValueError when the layout refers to missing parts or does not fit together."""

    check_unique_ids(layout)
    check_walls(layout)
    check_openings(layout)
    object_ids = {item.id for item in layout.objects}
    check_anchors(layout.objects, layout, object_ids)
    check_anchors(layout.volumes, layout, object_ids)
    for volume in layout.volumes:
        check_volume(volume)


def check_unique_ids(layout: Layout) -> None:
    """Make sure no two items in the layout share an id."""

    ids = [*layout.nodes]
    ids += [item.id for item in [*layout.walls, *layout.openings, *layout.objects, *layout.volumes]]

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
            raise ValueError("A wall can't have zero length")


def check_openings(layout: Layout) -> None:
    """Make sure every door and window fits inside its wall without overlapping another one."""

    walls = {wall.id: wall for wall in layout.walls}
    for opening in layout.openings:
        wall = walls.get(opening.wall)
        if wall is None:
            raise ValueError(f"Opening {opening.id} uses unknown wall {opening.wall}")

        # The opening must stay within the wall's length and height.
        if opening.offset < 0 or opening.offset + opening.width > layout.wall_length(wall):
            raise ValueError(f"The {opening.type} doesn't fit along its wall")
        if opening.sill < 0:
            raise ValueError(f"The {opening.type} can't start below the floor")
        if opening.sill + opening.height > wall.height:
            raise ValueError(f"The {opening.type} is too tall for its wall")
        check_leaf(opening)

    # Openings in the same wall must not overlap along the wall.
    for wall in layout.walls:
        openings = sorted(layout.openings_in(wall), key=lambda opening: opening.offset)
        for first, second in zip(openings, openings[1:]):
            if first.offset + first.width > second.offset:
                raise ValueError(describe_overlap(first.type, second.type))


def check_leaf(opening: Opening) -> None:
    """Refuse leaf settings that aren't known, and a leaf in a window."""

    if opening.leaf not in LEAVES:
        raise ValueError(f"A door's type must be one of {', '.join(LEAVES)}")
    if opening.swing not in SWINGS:
        raise ValueError(f"A door's leaf opens to the left or right side, not {opening.swing}")
    if opening.initial_state not in DOOR_STATES:
        states = f"{', '.join(DOOR_STATES[:-1])} or {DOOR_STATES[-1]}"
        raise ValueError(f"A door starts {states}, not {opening.initial_state}")
    if opening.type == "window" and opening.leaf != "none":
        raise ValueError("A window can't have a leaf")


def check_anchors(objects: list[PlacedObject] | list[Volume], layout: Layout, object_ids: set[str]) -> None:
    """Make sure every object (or volume) is anchored to a wall or object that exists, and not to itself.

    object_ids are the objects that may be anchored to; a task's objects may also use the layout's.
    """

    wall_ids = {wall.id for wall in layout.walls}
    for item in objects:
        anchor = item.anchor
        if isinstance(anchor, WallAnchor) and anchor.wall not in wall_ids:
            raise ValueError(f"Object {item.id} stands against unknown wall {anchor.wall}")
        if isinstance(anchor, ObjectAnchor) and (anchor.object not in object_ids or anchor.object == item.id):
            raise ValueError(f"Object {item.id} is anchored to unknown object {anchor.object}")


def describe_overlap(first_type: str, second_type: str) -> str:
    """Say which openings overlap, like "The door and the window overlap"."""

    if first_type == second_type:
        return f"The two {first_type}s overlap"

    return f"The {first_type} and the {second_type} overlap"
