"""Changes the properties of one wall, node, door or window in a layout, such as a window's height or a door's leaf.

The editor's properties box sends only the fields that were changed.
Each kind of item has its own set of fields that may be changed.
"""

from dataclasses import replace

from scene_toolkit.layout.layout_file import Layout

# The fields the editor may change, per kind of item.
EDITABLE_FIELDS = {
    "node": {"x", "y"},
    "wall": {"thickness", "height"},
    "opening": {"offset", "width", "height", "sill", "leaf", "swing", "initial_state"},
}

# Fields that hold one of a few words instead of a number; the layout check refuses unknown words.
CHOICE_FIELDS = {"leaf", "swing", "initial_state"}

# Fields that must be larger than zero.
SIZE_FIELDS = {"thickness", "height", "width", "depth"}

# Names used in messages, matching the labels in the editor's properties box.
FIELD_LABELS = {"offset": "From wall start", "sill": "Sill height", "along": "Along wall"}


def set_properties(layout: Layout, item_id: str, values: dict[str, float]) -> Layout:
    """Change some fields of one item and return the new layout.

    Raises a ValueError for unknown fields, values that aren't numbers, and sizes of zero or less.
    Whether the result still fits together (a window inside its wall) is checked when it's committed.
    """

    kind = find_kind(layout, item_id)
    choices = {name: str(value) for name, value in values.items() if name in CHOICE_FIELDS and kind == "opening"}
    numbers = read_numbers(kind, {name: value for name, value in values.items() if name not in choices})

    if kind == "node":
        return replace(layout, nodes={**layout.nodes, item_id: replace(layout.nodes[item_id], **numbers)})

    if kind == "wall":
        walls = [replace(wall, **numbers) if wall.id == item_id else wall for wall in layout.walls]
        return replace(layout, walls=walls)

    openings = [
        replace(opening, **numbers, **choices) if opening.id == item_id else opening for opening in layout.openings
    ]
    return replace(layout, openings=openings)


def find_kind(layout: Layout, item_id: str) -> str:
    """Return what kind of item an id belongs to, or raise when there is no such item."""

    if item_id in layout.nodes:
        return "node"
    if any(wall.id == item_id for wall in layout.walls):
        return "wall"
    if any(opening.id == item_id for opening in layout.openings):
        return "opening"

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
