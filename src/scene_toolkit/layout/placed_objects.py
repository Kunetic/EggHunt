"""Objects placed in a layout or a task, and the anchors that say where they are.

An object is a prefab with an id and its own settings. Its anchor ties it to something:
- the floor: a position and a rotation;
- a wall: a side of the wall, a distance along it, a height above the floor, and a gap between the wall
  and the object's back. The object faces away from the wall and follows it when the wall moves;
- the ceiling: a position and a rotation; the object's top touches the ceiling, or hangs a gap below it;
- nothing: a free spot anywhere in the room, at a height. A loose object there falls when the simulation starts;
- another object: a position and rotation relative to that object, or inside one of its slots,
  like a mug on a table's top. It follows that object when it moves.

The same format is used in layout files and task files.
All lengths are in meters and all rotations in degrees.
"""

from dataclasses import asdict, dataclass, field

WALL_SIDES = ("left", "right")  # Seen from the wall's start node, looking toward its end node.


@dataclass(frozen=True)
class FloorAnchor:
    """A spot on the floor, and which way the object turns."""

    x: float
    y: float
    rotation: float


@dataclass(frozen=True)
class WallAnchor:
    """A spot against one side of a wall.

    Along is the distance from the wall's start node to the object's middle.
    Gap is the room between the wall's face and the object's back.
    Height is how far the object's origin is above the floor, for things hung on the wall.
    """

    wall: str
    side: str
    along: float
    gap: float = 0.0
    height: float = 0.0


@dataclass(frozen=True)
class CeilingAnchor:
    """A spot on the ceiling, and which way the object turns. Gap is the room between the ceiling and the object's top."""

    x: float
    y: float
    rotation: float
    gap: float = 0.0


@dataclass(frozen=True)
class FreeAnchor:
    """A spot anywhere in the room, not tied to anything: a position with a height, and which way the object turns."""

    x: float
    y: float
    z: float
    rotation: float


@dataclass(frozen=True)
class ObjectAnchor:
    """A spot relative to another object, or inside one of its slots when a slot is named.

    X, y and rotation are measured in the slot (or the object), from its middle.
    """

    object: str
    x: float
    y: float
    rotation: float
    slot: str | None = None


Anchor = FloorAnchor | WallAnchor | CeilingAnchor | FreeAnchor | ObjectAnchor

# How a ceiling anchor is marked in a file, since its fields alone look like a floor anchor's.
CEILING_MARK = "ceiling"


@dataclass(frozen=True)
class PlacedObject:
    """A prefab placed under an id, with settings that differ from the prefab's defaults."""

    id: str
    prefab: str
    anchor: Anchor
    params: dict = field(default_factory=dict)


def object_from_dict(data: dict) -> PlacedObject:
    """Turn an object from a file into a PlacedObject."""

    return PlacedObject(
        id=data["id"], prefab=data["prefab"], anchor=anchor_from_dict(data["anchor"]), params=data.get("params", {})
    )


def object_to_dict(item: PlacedObject) -> dict:
    """Turn a PlacedObject into the plain data saved in a file; empty settings are left out."""

    data = {"id": item.id, "prefab": item.prefab, "anchor": anchor_to_dict(item.anchor)}
    if item.params:
        data["params"] = item.params

    return data


def anchor_from_dict(data: dict) -> Anchor:
    """Turn an anchor from a file into the right kind of anchor, by the fields it has.

    A wall anchor names a wall, an object anchor an object, a ceiling anchor has "ceiling": true,
    a free anchor has a height (z), and anything else is a floor anchor.
    """

    if data.get(CEILING_MARK):
        return CeilingAnchor(**{name: value for name, value in data.items() if name != CEILING_MARK})
    if "z" in data:
        return FreeAnchor(**data)
    if "wall" in data:
        anchor = WallAnchor(**data)
        if anchor.side not in WALL_SIDES:
            raise ValueError(f"A wall anchor's side must be 'left' or 'right', not '{anchor.side}'")
        return anchor
    if "object" in data:
        return ObjectAnchor(**data)

    return FloorAnchor(**data)


def anchor_to_dict(anchor: Anchor) -> dict:
    """Turn an anchor into plain data; an object anchor without a slot leaves the slot out."""

    data = asdict(anchor)
    if isinstance(anchor, ObjectAnchor) and anchor.slot is None:
        del data["slot"]
    if isinstance(anchor, CeilingAnchor):
        data = {CEILING_MARK: True, **data}

    return data
