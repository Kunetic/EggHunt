"""Volumes: boxes that get filled with objects by chance, following rules, when the scene is built.

A volume is attached to something with the same anchors as an object (see placed_objects.py):
the floor, a wall, the ceiling, nothing (free in the room), or another object. On an object it can sit in
one of the object's slots, like a table's top or a drawer's inside; without a size it takes the slot's size.
Its rules say what goes in it: which prefabs, how likely each one is, how many, how much room to keep
between them, and whether each gets a random turn. The objects themselves are never saved; they're made
from the file's seed each time (see scene_toolkit.spawning).

Like objects, volumes live in layout files and task files. All lengths are in meters.
"""

from dataclasses import dataclass

from scene_toolkit.layout.placed_objects import Anchor, ObjectAnchor, anchor_from_dict, anchor_to_dict

DEFAULT_GAP = 0.05  # Meters of room kept between the objects in a volume.


@dataclass(frozen=True)
class Volume:
    """A box, attached to something, and the rules for filling it.

    Size is the box's width, depth and height, or None to take the size of the slot it's in.
    Prefabs maps each prefab's name to how likely it is, compared to the others.
    Count is the fewest and the most objects to put in.
    """

    id: str
    anchor: Anchor
    size: tuple[float, float, float] | None
    prefabs: dict[str, float]
    count: tuple[int, int]
    gap: float = DEFAULT_GAP
    random_turn: bool = True

    @property
    def fits_slot(self) -> bool:
        """Whether the volume takes the size of the slot it's in."""

        return self.size is None


def volume_from_dict(data: dict) -> Volume:
    """Turn a volume from a file into a Volume; one without a size takes its slot's size."""

    size = data.get("size")

    return Volume(
        id=data["id"],
        anchor=anchor_from_dict(data["anchor"]),
        size=tuple(size) if size is not None else None,
        prefabs=dict(data["prefabs"]),
        count=tuple(data["count"]),
        gap=data.get("gap", DEFAULT_GAP),
        random_turn=data.get("random_turn", True),
    )


def volume_to_dict(volume: Volume) -> dict:
    """Turn a Volume into the plain data saved in a file; a volume that fits its slot leaves out its size."""

    data = {"id": volume.id, "anchor": anchor_to_dict(volume.anchor)}
    if volume.size is not None:
        data["size"] = list(volume.size)
    data |= {
        "prefabs": dict(volume.prefabs),
        "count": list(volume.count),
        "gap": volume.gap,
        "random_turn": volume.random_turn,
    }

    return data


def check_volume(volume: Volume) -> None:
    """Raise a ValueError when a volume's size or rules don't make sense.

    Whether its anchor points at something real is checked with the objects' anchors.
    """

    if volume.size is None:
        if not isinstance(volume.anchor, ObjectAnchor) or volume.anchor.slot is None:
            raise ValueError(f"Volume {volume.id} has no size, so it must sit in an object's slot")
    elif len(volume.size) != 3 or min(volume.size) <= 0:
        raise ValueError(f"Volume {volume.id} needs a width, depth and height above 0")

    if not volume.prefabs or min(volume.prefabs.values()) <= 0:
        raise ValueError(f"Volume {volume.id} needs at least one prefab, each with a chance above 0")

    fewest, most = volume.count
    if not 0 <= fewest <= most:
        raise ValueError(f"Volume {volume.id} needs a count from at least 0 up to at least that many")
    if volume.gap < 0:
        raise ValueError(f"Volume {volume.id} can't keep a negative gap")
