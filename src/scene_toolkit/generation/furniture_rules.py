"""Reads the rules that say which furniture goes in which kind of room, and how to place it.

The rules file has sets of pieces, and says which sets each kind of room gets. A living room that took in the
kitchen or the dining room, or one open-plan room, also gets the sets of the rooms the apartment doesn't have.
Each piece names a prefab, settings for it (a pair like [1.8, 2.4] is a range a value is drawn from), how it's
placed (see furnishing.py), and the volumes on its slots that props fill. All lengths are in meters.
Its lights section, when there is one, says which prefab lights every room, and how many square meters of floor
each one lights (see room_lights.py).
"""

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from scene_toolkit.generation.apartment_settings import draw
from scene_toolkit.generation.room_lights import LightRule

PLACES = ("wall", "front_of", "center", "around")
SIDES = ("left", "right", "opposite")  # The sides of its host a seat placed around it may take.


@dataclass(frozen=True)
class VolumeRule:
    """Props for one of a piece's slots: which prefabs, how likely each is, and how many."""

    slot: str
    prefabs: dict[str, float]
    count: tuple[int, int]


@dataclass(frozen=True)
class PieceRule:
    """One piece of furniture: its role in its set, its prefab and settings, and how it's placed.

    place is "wall" (back against a wall), "front_of" (in front of its host), "center" (on open floor) or
    "around" (chairs around their host table, or with sides, seats a gap off those sides of their host, out of
    "left", "right" and "opposite", count of them at most). front_clear is the floor kept free in front of a wall
    piece, clear the floor kept free all round a center piece. A piece with units is as long as a number of units
    of unit_width that fits along its wall. A piece with min_area only goes in a room at least that big.
    """

    role: str
    prefab: str
    place: str
    params: dict
    chance: float = 1.0
    host: str | None = None
    gap: float = 0.0
    front_clear: float = 0.0
    clear: float = 0.0
    units: tuple[int, int] | None = None
    unit_width: float = 0.0
    volumes: list[VolumeRule] = field(default_factory=list)
    min_area: float = 0.0
    sides: tuple[str, ...] | None = None
    count: tuple[int, int] | None = None


@dataclass(frozen=True)
class FurnitureRules:
    """The sets of pieces, and the sets each kind of room gets."""

    room_sets: dict[str, list[str]]
    sets: dict[str, list[PieceRule]]
    lights: LightRule | None = None


def load_rules(path: Path) -> FurnitureRules:
    """Read the furniture rules from a JSON file."""

    data = json.loads(path.read_text())
    sets = {name: [piece_rule(piece) for piece in pieces] for name, pieces in data["sets"].items()}

    lights = LightRule(**data["lights"]) if "lights" in data else None

    return FurnitureRules(room_sets=data["room_sets"], sets=sets, lights=lights)


def piece_rule(data: dict) -> PieceRule:
    """Turn one piece from the file into a PieceRule."""

    if data["place"] not in PLACES:
        raise ValueError(f"A piece is placed {', '.join(PLACES)}, not {data['place']}")
    volumes = [
        VolumeRule(volume["slot"], volume["prefabs"], tuple(volume["count"])) for volume in data.get("volumes", [])
    ]
    units = tuple(data["units"]) if "units" in data else None
    sides = tuple(data["sides"]) if "sides" in data else None
    if sides and not set(sides) <= set(SIDES):
        raise ValueError(f"A seat goes on the sides {', '.join(SIDES)} of its host, not {sides}")
    count = tuple(data["count"]) if "count" in data else None

    return PieceRule(**{**data, "units": units, "volumes": volumes, "sides": sides, "count": count})


def draw_params(rng: random.Random, params: dict) -> dict:
    """Draw a piece's settings: every pair in a list setting, like a size, is a range to draw a value from."""

    drawn = {}
    for name, value in params.items():
        if isinstance(value, list):
            drawn[name] = [draw(rng, tuple(item), 0.05) if isinstance(item, list) else item for item in value]
        else:
            drawn[name] = value

    return drawn
