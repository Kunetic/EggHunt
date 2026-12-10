"""Visual settings: the ranges a scene's sunlight, fill light and sky are drawn from, the materials its surfaces
may get, and what one scene drew.

A visual settings file has a section for the sun, the fill light, the sky and the room lights: every light named
"room_light" in a prefab, like a ceiling lamp's. In each, a single number is used as it
is, a pair of numbers is a range to draw a value from, and a list of colors (each red, green, blue from 0 to 1) is a
choice of colors. The sun's direction is an azimuth (degrees around the vertical, from the x axis) and an elevation
(degrees above the horizon); its softness is how big it looks, which softens its shadows.
Intensities are physical units for MuJoCo's Filament renderer: lux for the sun and the fill, candela for the sky
and the room lights.

The materials section lists the materials (see materials.py) to pick from: for the ground outside, for room
floors and walls by room kind, with "default" for kinds it doesn't name, and for furniture by prefab, for prefabs
with a material setting. Each room and object picks its own, unless an object's settings name its material;
each pick comes from the scene's seed and the room's or object's id, so adding or removing one doesn't change
what the others got.
The same seed always draws the same visuals.
"""

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

Color = tuple[float, float, float]

SEED_OFFSET = 2_000_003  # Visuals draw from their own random generator, made from the scene's seed and this.
ROOM_LIGHT = "room_light"  # The name a prefab gives a light that lights a room.


@dataclass(frozen=True)
class MaterialChoices:
    """The materials a scene's surfaces may get: the ground's, room floors' and walls' by room kind, and furniture's
    by prefab."""

    ground: list[str] = field(default_factory=list)
    floor: dict[str, list[str]] = field(default_factory=dict)
    wall: dict[str, list[str]] = field(default_factory=dict)
    furniture: dict[str, list[str]] = field(default_factory=dict)

    def pick(self, choices: dict[str, list[str]], kind: str, seed: int, key: str) -> str | None:
        """Pick a material for a room kind, from its own choices or the defaults, or None when there are none."""

        return pick_material(choices.get(kind, choices.get("default", [])), seed, key)


@dataclass(frozen=True)
class SceneVisuals:
    """The sunlight, fill light, sky and room lights of one scene, the materials it may use and the seed that picks
    them.
    The defaults are a clear midday, with no materials."""

    sun_azimuth: float = 135.0
    sun_elevation: float = 45.0
    sun_color: Color = (1.0, 0.96, 0.88)
    sun_intensity: float = 100000.0
    sun_softness: float = 0.1
    fill_color: Color = (0.35, 0.42, 0.55)
    fill_intensity: float = 8000.0
    sky_top: Color = (0.3, 0.5, 0.85)
    sky_horizon: Color = (0.85, 0.9, 0.95)
    sky_intensity: float = 20000.0
    room_light_color: Color = (1.0, 0.9, 0.75)
    room_light_intensity: float = 1000.0
    materials: MaterialChoices = field(default_factory=MaterialChoices)
    seed: int = 0


def load_visual_settings(path: Path) -> dict:
    """Read a visual settings file."""

    return json.loads(path.read_text())


def draw_visuals(settings: dict, seed: int) -> SceneVisuals:
    """Draw a scene's visuals from the settings' ranges and choices."""

    rng = random.Random(seed + SEED_OFFSET)
    sun, fill, sky, room = settings["sun"], settings["fill"], settings["sky"], settings["room_lights"]

    return SceneVisuals(
        sun_azimuth=draw_number(rng, sun["azimuth"]),
        sun_elevation=draw_number(rng, sun["elevation"]),
        sun_color=draw_color(rng, sun["colors"]),
        sun_intensity=draw_number(rng, sun["intensity"]),
        sun_softness=draw_number(rng, sun["softness"]),
        fill_color=draw_color(rng, fill["colors"]),
        fill_intensity=draw_number(rng, fill["intensity"]),
        sky_top=draw_color(rng, sky["top_colors"]),
        sky_horizon=draw_color(rng, sky["horizon_colors"]),
        sky_intensity=draw_number(rng, sky["intensity"]),
        room_light_color=draw_color(rng, room["colors"]),
        room_light_intensity=draw_number(rng, room["intensity"]),
        materials=read_material_choices(settings.get("materials", {})),
        seed=seed,
    )


def read_material_choices(data: dict) -> MaterialChoices:
    """Read the materials section of a visual settings file."""

    return MaterialChoices(
        data.get("ground", []), data.get("floor", {}), data.get("wall", {}), data.get("furniture", {})
    )


def pick_material(choices: list[str], seed: int, key: str) -> str | None:
    """Pick one of a list of materials for something, from a seed and a key naming that thing, or None from none."""

    if not choices:
        return None

    return random.Random(f"{seed}/{key}").choice(choices)


def draw_number(rng: random.Random, value: float | list[float]) -> float:
    """Return a number as it is, or draw one from a pair that's a range."""

    if isinstance(value, list):
        return rng.uniform(*value)

    return float(value)


def draw_color(rng: random.Random, colors: list[list[float]]) -> Color:
    """Pick one color from a list of colors."""

    return tuple(rng.choice(colors))
