"""Builds a kitchen counter: a run of base units with drawers, under one worktop.

The counter stands on the floor around its origin, with its front facing its own -y side, so a wall anchor puts
its back against the wall. Each unit is an open-fronted frame (two sides, a bottom and a back) holding a stack of
drawers (see drawers.py). Drawers are numbered unit by unit, from the counter's -x end, each unit from the top down.
The worktop overhangs the front a little.

Slots: "slot_top" on the worktop, and "slot_drawer_<n>" inside each drawer.
"""

import mujoco

from scene_toolkit.prefabs.builders.drawers import FRONT_COLOR, PANEL, add_drawer
from scene_toolkit.prefabs.slots import add_slot
from scene_toolkit.scene.shapes import Surface, add_box, surface
from scene_toolkit.scene.wall_geometry import Box

WORKTOP_THICKNESS = 0.03
OVERHANG = 0.02  # Meters the worktop sticks out over the units' fronts.
PLINTH = 0.1  # Meters of recessed base under the units, where feet go.
PLINTH_SETBACK = 0.05  # Meters the plinth sits back from the units' fronts.
SLOT_HEIGHT = 0.3  # Meters of room above the worktop that things put on it may use.
UNIT_COLOR = [0.85, 0.85, 0.82, 1.0]
WORKTOP_COLOR = [0.3, 0.3, 0.32, 1.0]


def build_kitchen_counter(size: list[float], units: int, drawers: int, material: str | None = None) -> mujoco.MjSpec:
    """Build a counter of a given width, depth and height (the worktop's top) in meters, of a number of base units,
    each with a number of drawers. A material, when given, covers the units, the plinth and the drawer fronts."""

    width, depth, height = size
    spec = mujoco.MjSpec()
    finish = surface(spec, material, UNIT_COLOR)
    fronts = surface(spec, material, FRONT_COLOR)
    body = spec.worldbody.add_body(name="kitchen_counter")

    # The worktop over the whole run, its front overhanging the units.
    unit_depth = depth - OVERHANG
    top_half = (width / 2, depth / 2, WORKTOP_THICKNESS / 2)
    add_box(body, "worktop", Box((0, 0, height - WORKTOP_THICKNESS / 2), top_half, 0.0), WORKTOP_COLOR)
    add_slot(body, "top", (0, 0, height + SLOT_HEIGHT / 2), (width / 2, depth / 2, SLOT_HEIGHT / 2))

    # The plinth under the units, set back from their fronts.
    plinth_half = (width / 2, unit_depth / 2 - PLINTH_SETBACK / 2, PLINTH / 2)
    add_box(body, "plinth", Box((0, OVERHANG / 2 + PLINTH_SETBACK / 2, PLINTH / 2), plinth_half, 0.0), finish)

    # The units side by side, each a frame with its drawers.
    unit_width = width / units
    unit_height = height - WORKTOP_THICKNESS - PLINTH
    drawer_height = (unit_height - PANEL) / drawers
    unit = body.add_body(name="units", pos=[0, OVERHANG / 2, PLINTH])
    for index in range(units):
        middle_x = -width / 2 + (index + 0.5) * unit_width
        add_unit_frame(unit, index, middle_x, unit_width, unit_depth, unit_height, finish)
        for row in range(drawers):
            middle_z = unit_height - (row + 0.5) * drawer_height
            number = index * drawers + row + 1
            add_drawer(unit, number, unit_width, unit_depth, drawer_height, middle_z, middle_x, fronts)

    return spec


def add_unit_frame(
    body: mujoco.MjsBody, index: int, middle_x: float, width: float, depth: float, height: float, finish: Surface
) -> None:
    """Add one unit's open-fronted frame: two sides, a bottom and a back."""

    half_width, half_depth, half_panel = width / 2, depth / 2, PANEL / 2
    inner_half_width = half_width - PANEL
    for side, sign in enumerate([-1, 1]):
        board = Box(
            (middle_x + sign * (half_width - half_panel), 0, height / 2), (half_panel, half_depth, height / 2), 0.0
        )
        add_box(body, f"unit_{index}_side_{side}", board, finish)
    bottom = Box((middle_x, 0, half_panel), (inner_half_width, half_depth, half_panel), 0.0)
    add_box(body, f"unit_{index}_bottom", bottom, finish)
    back = Box((middle_x, half_depth - half_panel, height / 2), (inner_half_width, half_panel, height / 2 - PANEL), 0.0)
    add_box(body, f"unit_{index}_back", back, finish)
