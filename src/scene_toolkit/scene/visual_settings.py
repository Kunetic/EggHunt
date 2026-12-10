"""Visual settings: the ranges a scene's sunlight, fill light and sky are drawn from, and what one scene drew.

A visual settings file has a section for the sun, the fill light and the sky. In it, a single number is used as it
is, a pair of numbers is a range to draw a value from, and a list of colors (each red, green, blue from 0 to 1) is a
choice of colors. The sun's direction is an azimuth (degrees around the vertical, from the x axis) and an elevation
(degrees above the horizon); its softness is how big it looks, which softens its shadows.
Intensities are physical units for MuJoCo's Filament renderer: lux for the sun and the fill, candela for the sky.
The same seed always draws the same visuals.
"""

import json
import random
from dataclasses import dataclass
from pathlib import Path

Color = tuple[float, float, float]

SEED_OFFSET = 2_000_003  # Visuals draw from their own random generator, made from the scene's seed and this.


@dataclass(frozen=True)
class SceneVisuals:
    """The sunlight, fill light and sky of one scene. The defaults are a clear midday."""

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


def load_visual_settings(path: Path) -> dict:
    """Read a visual settings file."""

    return json.loads(path.read_text())


def draw_visuals(settings: dict, seed: int) -> SceneVisuals:
    """Draw a scene's visuals from the settings' ranges and choices."""

    rng = random.Random(seed + SEED_OFFSET)
    sun, fill, sky = settings["sun"], settings["fill"], settings["sky"]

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
    )


def draw_number(rng: random.Random, value: float | list[float]) -> float:
    """Return a number as it is, or draw one from a pair that's a range."""

    if isinstance(value, list):
        return rng.uniform(*value)

    return float(value)


def draw_color(rng: random.Random, colors: list[list[float]]) -> Color:
    """Pick one color from a list of colors."""

    return tuple(rng.choice(colors))
