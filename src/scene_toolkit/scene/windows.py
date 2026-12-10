"""Builds the windows for a layout's window openings: a frame, like a door's but closed at the bottom.

Each window is one body named after its opening, at its sill, in the opening's middle on the wall's center line,
like a door (see doors.py). Its parts are named "<opening id>/<part>".
Windows are part of their wall, so they're in the walls' geom group and hide with them.
They have no glass: Filament shadows see-through things as if they were solid, so glass would keep the sun out.
"""

import mujoco

from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.scene.doors import add_frame, add_opening_body


def add_windows(scene: mujoco.MjSpec, layout: Layout, group: int) -> None:
    """Add a frame to every window opening, in a geom group."""

    walls = {wall.id: wall for wall in layout.walls}
    for opening in layout.openings:
        if opening.type == "window":
            wall = walls[opening.wall]
            body = add_opening_body(scene, layout, wall, opening)
            add_frame(body, opening.width, opening.height, wall.thickness, closed_bottom=True, group=group)
