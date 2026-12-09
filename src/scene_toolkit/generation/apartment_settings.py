"""The settings that shape randomly generated apartments, read from a JSON file.

A setting given as a pair, like "width": [5, 10], is a range: each apartment draws its own value from it.
The generator (see apartment_generator.py) draws every value with one random generator, made from the seed,
so the same seed and settings always give the same apartment.
All lengths are in meters and all areas in square meters.
"""

import json
import random
from dataclasses import dataclass, fields
from pathlib import Path

Range = tuple[float, float]


@dataclass(frozen=True)
class ApartmentSettings:
    """Everything the generator may vary, and the limits every apartment keeps to."""

    width: Range  # The outline's short side.
    depth: Range  # The outline's long side.
    l_shape_chance: float
    l_cut: Range  # The corner cut out of an L-shape, as a share of each side.
    window_sides: dict[int, float]  # Chances for 1, 2, 3 or 4 sides of the outline facing outside.
    bedrooms: tuple[int, int]
    bathrooms: tuple[int, int]
    open_plan_chance: float  # The chance that living room, kitchen and dining room form one space.
    day_area: Range  # The largest the day zone may be; a deeper outline is cut short.
    corner_room_chance: float  # The chance that a room takes in a neighbor to become an L (see corner_rooms.py).
    hallway_end_room_chance: float  # The chance a room takes in a hallway end on the outline (see hallway_ends.py).
    room_areas: dict[str, Range]  # Areas for main_bedroom, bedroom and bathroom.
    min_room_width: float
    min_small_room_width: float  # For bathrooms and kitchens.
    max_aspect: float  # How much longer than wide a room may be.
    hallway_width: Range
    outer_thickness: float
    inner_thickness: float
    wall_height: Range
    door_width: Range
    door_height: float
    door_corner_gap: float  # Meters between a door's casing and the nearest wall across its path.
    window_width: Range
    window_sill: Range
    window_height: Range
    window_share: float  # How much of a room's outside wall may be window.
    back_door_chance: float
    max_tries: int  # How many plans to try before giving up on a seed.


def load_settings(path: Path, overrides: dict | None = None) -> ApartmentSettings:
    """Read the settings from a JSON file, with any overrides replacing values from the file."""

    data = {**json.loads(path.read_text()), **(overrides or {})}
    names = {field.name for field in fields(ApartmentSettings)}
    unknown = sorted(set(data) - names)
    if unknown:
        raise ValueError(f"Unknown apartment settings: {unknown}")

    # JSON has no tuples and no number keys, so turn ranges into pairs and the side counts into numbers.
    data["window_sides"] = {int(count): chance for count, chance in data["window_sides"].items()}
    data["room_areas"] = {kind: tuple(area) for kind, area in data["room_areas"].items()}
    for name, value in data.items():
        if isinstance(value, list):
            data[name] = tuple(value)

    return ApartmentSettings(**data)


def draw(rng: random.Random, value_range: Range, step: float = 0.05) -> float:
    """Draw a value from a range, rounded to a step, like 5 cm for lengths, so plans have tidy sizes."""

    value = rng.uniform(*value_range)

    return round(round(value / step) * step, 6)


def draw_count(rng: random.Random, count_range: tuple[int, int]) -> int:
    """Draw a whole number from a range, both ends included."""

    return rng.randint(*count_range)


def draw_choice(rng: random.Random, chances: dict) -> object:
    """Draw one of the keys of a dictionary of chances."""

    keys = list(chances)

    return rng.choices(keys, weights=[chances[key] for key in keys])[0]
