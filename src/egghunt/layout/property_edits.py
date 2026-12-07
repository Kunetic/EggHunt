"""Changes the properties of one item in a layout, such as a window's height.

The editor's properties box sends only the fields that were changed.
Each kind of item has its own set of fields that may be changed.
The robot's start spot has no id of its own in the layout; it is called "robot" here.
"""

from dataclasses import replace

from egghunt.layout.layout_file import Furniture, Layout

ROBOT_ID = "robot"

# The fields the editor may change, per kind of item.
EDITABLE_FIELDS = {
    "node": {"x", "y"},
    "wall": {"thickness", "height"},
    "opening": {"offset", "width", "height", "sill"},
    "furniture": {"x", "y", "rotation", "width", "depth", "height"},
    "robot": {"x", "y", "rotation"},
}

# Fields that must be larger than zero.
SIZE_FIELDS = {"thickness", "height", "width", "depth"}

# Names used in messages, matching the labels in the editor's properties box.
FIELD_LABELS = {"offset": "From wall start", "sill": "Sill height"}

# Furniture keeps its size as one (width, depth, height) list.
FURNITURE_SIZE_FIELDS = ("width", "depth", "height")


def set_properties(layout: Layout, item_id: str, values: dict[str, float]) -> Layout:
    """Change some fields of one item and return the new layout.

    Raises a ValueError for unknown fields, values that aren't numbers, and sizes of zero or less.
    Whether the result still fits together (a window inside its wall) is checked when it's committed.
    """

    kind = find_kind(layout, item_id)
    numbers = read_numbers(kind, values)

    if kind == "node":
        return replace(layout, nodes={**layout.nodes, item_id: replace(layout.nodes[item_id], **numbers)})

    if kind == "wall":
        walls = [replace(wall, **numbers) if wall.id == item_id else wall for wall in layout.walls]
        return replace(layout, walls=walls)

    if kind == "opening":
        openings = [replace(opening, **numbers) if opening.id == item_id else opening for opening in layout.openings]
        return replace(layout, openings=openings)

    if kind == "furniture":
        furniture = [change_furniture(piece, numbers) if piece.id == item_id else piece for piece in layout.furniture]
        return replace(layout, furniture=furniture)

    return replace(layout, robot_start=replace(layout.robot_start, **numbers))


def find_kind(layout: Layout, item_id: str) -> str:
    """Return what kind of item an id belongs to, or raise when there is no such item."""

    if item_id == ROBOT_ID:
        return "robot"
    if item_id in layout.nodes:
        return "node"
    if any(wall.id == item_id for wall in layout.walls):
        return "wall"
    if any(opening.id == item_id for opening in layout.openings):
        return "opening"
    if any(piece.id == item_id for piece in layout.furniture):
        return "furniture"

    raise ValueError(f"Unknown item {item_id}")


def read_numbers(kind: str, values: dict) -> dict[str, float]:
    """Turn the sent values into numbers, refusing fields this kind doesn't have and sizes below zero."""

    unknown = set(values) - EDITABLE_FIELDS[kind]
    if unknown:
        raise ValueError(f"A {kind} has no field {', '.join(sorted(unknown))}")

    numbers = {}
    for name, value in values.items():
        label = FIELD_LABELS.get(name, name.capitalize())
        try:
            numbers[name] = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be a number") from None

        if name in SIZE_FIELDS and numbers[name] <= 0:
            raise ValueError(f"{label} must be more than 0")

    return numbers


def change_furniture(piece: Furniture, numbers: dict[str, float]) -> Furniture:
    """Return a piece of furniture with changed position, rotation or size."""

    size = tuple(numbers.get(name, current) for name, current in zip(FURNITURE_SIZE_FIELDS, piece.size))
    placement = {name: value for name, value in numbers.items() if name not in FURNITURE_SIZE_FIELDS}

    return replace(piece, size=size, **placement)
