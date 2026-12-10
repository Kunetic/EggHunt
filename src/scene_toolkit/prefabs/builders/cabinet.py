"""Builds a cabinet with a stack of drawers that slide out.

The cabinet stands on the floor around its origin, with its front facing its own -y side.
Its frame is an open-fronted box: two sides, a top, a bottom and a back. The drawers are built by drawers.py.
Drawers are numbered from the top down: drawer_1 is the top drawer.

Slots: "slot_top" on the cabinet's top, and "slot_drawer_<n>" inside each drawer.
"""

import mujoco

from scene_toolkit.prefabs.builders.drawers import FRONT_COLOR, PANEL, add_drawer
from scene_toolkit.prefabs.slots import add_slot
from scene_toolkit.scene.shapes import Surface, add_box, surface
from scene_toolkit.scene.wall_geometry import Box

SLOT_HEIGHT = 0.3  # Meters of room above the top that things put on it may use.

FRAME_COLOR = [0.82, 0.74, 0.6, 1.0]  # Light oak.


def build_cabinet(size: list[float], drawers: int, material: str | None = None) -> mujoco.MjSpec:
    """Build a cabinet of a given width, depth and height in meters, with a number of drawers.

    A material, when given, covers its frame and drawer fronts.
    """

    width, depth, height = size
    spec = mujoco.MjSpec()
    wood = surface(spec, material, FRAME_COLOR)
    fronts = surface(spec, material, FRONT_COLOR)
    body = spec.worldbody.add_body(name="cabinet")

    add_frame(body, width, depth, height, wood)
    add_slot(body, "top", (0, 0, height + SLOT_HEIGHT / 2), (width / 2, depth / 2, SLOT_HEIGHT / 2))

    # Split the room inside the frame evenly over the drawers, from the top down.
    drawer_height = (height - 2 * PANEL) / drawers
    for number in range(1, drawers + 1):
        middle_z = height - PANEL - (number - 0.5) * drawer_height
        add_drawer(body, number, width, depth, drawer_height, middle_z, front=fronts)

    return spec


def add_frame(body: mujoco.MjsBody, width: float, depth: float, height: float, wood: Surface) -> None:
    """Add the open-fronted box the drawers slide in: two sides, a top, a bottom and a back."""

    half_width, half_depth, half_panel = width / 2, depth / 2, PANEL / 2
    inner_half_width = half_width - PANEL

    for index, sign in enumerate([-1, 1]):
        side = Box((sign * (half_width - half_panel), 0, height / 2), (half_panel, half_depth, height / 2), 0.0)
        add_box(body, f"side_{index}", side, wood)

    add_box(body, "top", Box((0, 0, height - half_panel), (inner_half_width, half_depth, half_panel), 0.0), wood)
    add_box(body, "bottom", Box((0, 0, half_panel), (inner_half_width, half_depth, half_panel), 0.0), wood)
    back = Box((0, half_depth - half_panel, height / 2), (inner_half_width, half_panel, height / 2 - PANEL), 0.0)
    add_box(body, "back", back, wood)
