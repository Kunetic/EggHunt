"""Adds a scene's daylight: a sky, the sun, and a fill light, with soft shadows.

- The sky is a gradient from its top color down to its horizon color. It also lights the scene evenly from all
  around (an image light), so places out of the sun's reach aren't pitch black.
- The sun is a directional light that casts soft shadows.
- The fill light shines exactly the other way, without shadows, tinting the sides the sun doesn't reach,
  like light scattered by the air.

The scene is tuned for MuJoCo's Filament renderer, which lights it with the physical intensities.
The classic renderer ignores those and uses each light's diffuse color, which is set to look reasonable there too;
it has no image lights and no soft shadows.
"""

import math

import mujoco

from scene_toolkit.scene.visual_settings import Color, SceneVisuals

SKY_TEXTURE = "sky"
SKY_TEXTURE_SIZE = 512  # Pixels.
SUN_DISTANCE = 10.0  # Meters from the scene's middle to where the directional lights are put, toward the sun.
SHADOW_MAP_SIZE = 4096  # Texels on a side of each shadow map; Filament uses at most 2048, the classic renderer all.
SHADOW_TYPE = "pcss"  # Filament's soft shadows, which grow softer further from what casts them.
CLASSIC_SUN_SHARE = 0.7  # How much of its color the sun's diffuse light is, in the classic renderer.
CLASSIC_FILL_SHARE = 0.5  # The same, for the fill light.


def add_sky(scene: mujoco.MjSpec, visuals: SceneVisuals) -> None:
    """Add the sky's gradient, and an image light that lights the scene from it."""

    scene.add_texture(
        name=SKY_TEXTURE,
        type=mujoco.mjtTexture.mjTEXTURE_SKYBOX,
        builtin=mujoco.mjtBuiltin.mjBUILTIN_GRADIENT,
        rgb1=list(visuals.sky_top),
        rgb2=list(visuals.sky_horizon),
        width=SKY_TEXTURE_SIZE,
        height=SKY_TEXTURE_SIZE,
    )
    # The classic renderer has no image lights, so this one gives it no light.
    scene.worldbody.add_light(
        name="sky_light",
        type=mujoco.mjtLightType.mjLIGHT_IMAGE,
        texture=SKY_TEXTURE,
        intensity=visuals.sky_intensity,
        diffuse=[0, 0, 0],
        specular=[0, 0, 0],
        castshadow=False,
    )


def add_sun_and_fill(scene: mujoco.MjSpec, visuals: SceneVisuals, center: tuple[float, float, float]) -> None:
    """Add the sun, shining from its direction onto the scene's middle, and the fill light, shining the other way."""

    toward_sun = sun_direction(visuals.sun_azimuth, visuals.sun_elevation)
    sun = add_directional_light(
        scene, "sun", center, toward_sun, visuals.sun_color, visuals.sun_intensity, CLASSIC_SUN_SHARE, True
    )
    sun.bulbradius = visuals.sun_softness
    away_from_sun = (-toward_sun[0], -toward_sun[1], -toward_sun[2])
    add_directional_light(
        scene, "fill", center, away_from_sun, visuals.fill_color, visuals.fill_intensity, CLASSIC_FILL_SHARE, False
    )


def sun_direction(azimuth: float, elevation: float) -> tuple[float, float, float]:
    """Return the unit direction from the scene toward the sun, from its azimuth and elevation in degrees."""

    azimuth, elevation = math.radians(azimuth), math.radians(elevation)

    return (
        math.cos(elevation) * math.cos(azimuth),
        math.cos(elevation) * math.sin(azimuth),
        math.sin(elevation),
    )


def add_directional_light(
    scene: mujoco.MjSpec,
    name: str,
    center: tuple[float, float, float],
    toward_light: tuple[float, float, float],
    color: Color,
    intensity: float,
    classic_share: float,
    castshadow: bool,
) -> mujoco.MjsLight:
    """Add a directional light that shines from a direction onto the scene's middle, and return it."""

    return scene.worldbody.add_light(
        name=name,
        type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL,
        pos=[center[index] + SUN_DISTANCE * toward_light[index] for index in range(3)],
        dir=[-component for component in toward_light],
        diffuse=[classic_share * channel for channel in color],
        specular=[0.1, 0.1, 0.1],
        intensity=intensity,
        castshadow=castshadow,
    )


def use_soft_shadows(scene: mujoco.MjSpec) -> None:
    """Make shadow maps sharper, and Filament's shadows soft."""

    scene.visual.quality.shadowsize = SHADOW_MAP_SIZE
    scene.add_text(name="filament.shadows.type", data=SHADOW_TYPE)
    scene.add_numeric(name="filament.shadows.map_size", data=[SHADOW_MAP_SIZE])


def turn_off_ambient_occlusion(scene: mujoco.MjSpec) -> None:
    """Turn off Filament's screen-space ambient occlusion, which is on by default: it speckles flat walls with grain
    in views from further away, while the lamps and the sun's shadows give the rooms their depth already."""

    scene.add_numeric(name="filament.ao.enabled", data=[0])
