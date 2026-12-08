"""Changes the properties of one item in a layout, such as a window's height.

The editor's properties box sends only the fields that were changed.
Each kind of item has its own set of fields that may be changed.
"""

from dataclasses import replace

from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.layout.placed_objects import PlacedObject, WallAnchor

# The fields the editor may change, per kind of item.
EDITABLE_FIELDS = {
    "node": {"x", "y"},
    "wall": {"thickness", "height"},
    "opening": {"offset", "width", "height", "sill"},
    "object": {"x", "y", "rotation", "along", "gap", "width", "depth", "height"},
}

# Fields that must be larger than zero.
SIZE_FIELDS = {"thickness", "height", "width", "depth"}

# Names used in messages, matching the labels in the editor's properties box.
FIELD_LABELS = {"offset": "From wall start", "sill": "Sill height", "along": "Along wall"}

# An object's size setting is one (width, depth, height) list.
SIZE_PARAM = "size"
SIZE_PARTS = ("width", "depth", "height")

# The anchor fields an object has, by whether it stands against a wall.
WALL_ANCHOR_FIELDS = {"along", "gap"}
OTHER_ANCHOR_FIELDS = {"x", "y", "rotation"}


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

    objects = [change_object(item, numbers) if item.id == item_id else item for item in layout.objects]
    return replace(layout, objects=objects)


def find_kind(layout: Layout, item_id: str) -> str:
    """Return what kind of item an id belongs to, or raise when there is no such item."""

    if item_id in layout.nodes:
        return "node"
    if any(wall.id == item_id for wall in layout.walls):
        return "wall"
    if any(opening.id == item_id for opening in layout.openings):
        return "opening"
    if any(item.id == item_id for item in layout.objects):
        return "object"

    raise ValueError(f"Unknown item {item_id}")


def read_numbers(kind: str, values: dict, allowed: set[str] | None = None) -> dict[str, float]:
    """Turn the sent values into numbers, refusing fields this kind doesn't have and sizes below zero.

    The allowed fields default to the ones listed for this kind in EDITABLE_FIELDS.
    """

    unknown = set(values) - (EDITABLE_FIELDS[kind] if allowed is None else allowed)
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


def change_object(item: PlacedObject, numbers: dict[str, float]) -> PlacedObject:
    """Return an object with changed anchor fields or size.

    Only the fields its anchor has can change, and a size only when the object has a size setting.
    """

    anchor_fields = WALL_ANCHOR_FIELDS if isinstance(item.anchor, WallAnchor) else OTHER_ANCHOR_FIELDS
    size_fields = set(SIZE_PARTS) if SIZE_PARAM in item.params else set()
    unknown = set(numbers) - anchor_fields - size_fields
    if unknown:
        raise ValueError(f"{item.id} has no field {', '.join(sorted(unknown))}")

    # Change the anchor, and the size setting part by part.
    anchor = replace(item.anchor, **{name: value for name, value in numbers.items() if name in anchor_fields})
    params = dict(item.params)
    if size_fields & set(numbers):
        params[SIZE_PARAM] = [numbers.get(name, current) for name, current in zip(SIZE_PARTS, item.params[SIZE_PARAM])]

    return replace(item, anchor=anchor, params=params)
