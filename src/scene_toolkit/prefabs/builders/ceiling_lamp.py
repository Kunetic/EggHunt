"""Builds a ceiling lamp: a round, glowing shade, with a spot light under it shining down into the room.

The lamp's origin is the middle of its shade's bottom; hung from the ceiling, its top touches it.
The shade is in geom group 4, with the scene's ceiling, so it hides with the ceiling in views from above.
The light is named "room_light", so a scene can give all its room lights one color and brightness
(see visual_settings.py); its own are only defaults. It casts shadows, so furniture darkens the floor under it.
"""

import mujoco

from scene_toolkit.scene.visual_settings import ROOM_LIGHT

SHADE_HEIGHT = 0.06  # Meters.
SHADE_GROUP = 4
SHADE_COLOR = [1.0, 0.97, 0.9, 1.0]
# Degrees (always, for lights) from straight down to the cone's edge. Filament draws a light's shadows from a map of
# at most 2048 texels on a side, spread over the cone: a narrower cone keeps them sharp.
CUTOFF = 45.0
SOFTNESS = 0.7  # The outer share of the cone over which the light fades out.
INTENSITY = 1000.0  # Candela.
COLOR = [1.0, 0.9, 0.75]


def build_ceiling_lamp(radius: float) -> mujoco.MjSpec:
    """Build a ceiling lamp with a shade of a given radius, in meters."""

    spec = mujoco.MjSpec()
    spec.add_material(name="glow", rgba=SHADE_COLOR, emission=1.0)
    body = spec.worldbody.add_body(name="ceiling_lamp")
    body.add_geom(
        name="shade",
        type=mujoco.mjtGeom.mjGEOM_CYLINDER,
        pos=[0, 0, SHADE_HEIGHT / 2],
        size=[radius, SHADE_HEIGHT / 2, 0],
        material="glow",
        group=SHADE_GROUP,
    )
    body.add_light(
        name=ROOM_LIGHT,
        type=mujoco.mjtLightType.mjLIGHT_SPOT,
        pos=[0, 0, -0.01],
        dir=[0, 0, -1],
        cutoff=CUTOFF,
        softness=SOFTNESS,
        intensity=INTENSITY,
        diffuse=COLOR,
        castshadow=True,
    )

    return spec
