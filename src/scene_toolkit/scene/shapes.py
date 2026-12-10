"""Adds simple shapes to the bodies of a MuJoCo model specification.

A shape's surface is either a color (red, green, blue, alpha from 0 to 1) or the name of a material.
"""

import mujoco

from scene_toolkit.scene.rotations import yaw_to_quat
from scene_toolkit.scene.wall_geometry import Box

Surface = list[float] | str


def surface(spec: mujoco.MjSpec, material: str | None, color: list[float]) -> Surface:
    """Return the surface for a prefab's parts: a material when one is given, else the color.

    The prefab gets a stand-in material of that color, so it builds on its own; placed in a scene, its parts take
    the scene's material of that name instead (see materials.py).
    """

    if material is None:
        return color
    if not spec.material(material):
        spec.add_material(name=material, rgba=color)

    return material


def add_box(body: mujoco.MjsBody, name: str, box: Box, color: Surface, group: int = 0) -> None:
    """Add a box shape with a color or material to a body, in a geom group that viewers can show or hide."""

    look = {"material": color} if isinstance(color, str) else {"rgba": color}
    body.add_geom(
        name=name,
        type=mujoco.mjtGeom.mjGEOM_BOX,
        pos=list(box.center),
        quat=yaw_to_quat(box.yaw),
        size=list(box.half_size),
        group=group,
        **look,
    )
