"""Adds simple shapes to the bodies of a MuJoCo model specification."""

import mujoco

from scene_toolkit.scene.rotations import yaw_to_quat
from scene_toolkit.scene.wall_geometry import Box


def add_box(body: mujoco.MjsBody, name: str, box: Box, color: list[float], group: int = 0) -> None:
    """Add a box shape to a body, in a geom group that viewers can show or hide."""

    body.add_geom(
        name=name,
        type=mujoco.mjtGeom.mjGEOM_BOX,
        pos=list(box.center),
        quat=yaw_to_quat(box.yaw),
        size=list(box.half_size),
        rgba=color,
        group=group,
    )
