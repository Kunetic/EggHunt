"""Builds a plastic Easter egg: a small ellipsoid that moves freely.

The size and weight match a common plastic egg: about 50 by 70 mm and 15 grams.
The egg lies on its side, with its long axis level.

The egg has twisting and rolling friction as well as sliding friction (condim 6).
Each gripper finger touches it at about one point, and with sliding friction alone
the egg can pivot around the line between those two points and slip out of the hand.
"""

import math

import mujoco

EGG_RADIUS = 0.025  # Meters; half the egg's width.
EGG_HALF_LENGTH = 0.035  # Meters; half the egg's length.
EGG_MASS = 0.015  # Kilograms.
EGG_COLOR = [0.95, 0.55, 0.75, 1.0]  # Pastel pink.
EGG_CONTACT_DIMENSIONS = 6  # Sliding, twisting and rolling friction.

# Turned a quarter around the x-axis, so the egg's long axis lies level.
LYING_QUAT = [math.cos(math.pi / 4), math.sin(math.pi / 4), 0.0, 0.0]


def add_egg(scene: mujoco.MjSpec, egg_id: str, position: tuple[float, float, float]) -> None:
    """Add an egg lying on its side, with its center at a position in meters."""

    body = scene.worldbody.add_body(name=egg_id, pos=list(position), quat=LYING_QUAT)
    body.add_freejoint(name=f"{egg_id}_joint")
    body.add_geom(
        name=f"{egg_id}_shell",
        type=mujoco.mjtGeom.mjGEOM_ELLIPSOID,
        size=[EGG_RADIUS, EGG_RADIUS, EGG_HALF_LENGTH],
        mass=EGG_MASS,
        rgba=EGG_COLOR,
        condim=EGG_CONTACT_DIMENSIONS,
    )
