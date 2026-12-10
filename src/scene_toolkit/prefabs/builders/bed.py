"""Builds a bed: a frame with a mattress on it, and a headboard at its head.

The bed stands on the floor around its origin. Its head is its own +y side, so a wall anchor puts the headboard
against the wall and the foot of the bed points into the room. The mattress is a slot ("slot_top").
"""

import mujoco

from scene_toolkit.prefabs.slots import add_slot
from scene_toolkit.scene.shapes import add_box, surface
from scene_toolkit.scene.wall_geometry import Box

FRAME_HEIGHT = 0.3  # Meters from the floor to the top of the frame, where the mattress lies.
HEADBOARD_THICKNESS = 0.05
SLOT_HEIGHT = 0.3  # Meters of room above the mattress that things put on it may use.
FRAME_COLOR = [0.45, 0.33, 0.24, 1.0]
MATTRESS_COLOR = [0.92, 0.92, 0.9, 1.0]


def build_bed(size: list[float], headboard_height: float, material: str | None = None) -> mujoco.MjSpec:
    """Build a bed of a given width, length and height (the top of its mattress), with a headboard rising to
    headboard_height, all in meters. A material, when given, covers the frame and headboard."""

    width, length, height = size
    spec = mujoco.MjSpec()
    frame_surface = surface(spec, material, FRAME_COLOR)
    body = spec.worldbody.add_body(name="bed")
    half_width, half_length = width / 2, length / 2

    # The headboard along the head, then the frame and the mattress in front of it.
    head_y = half_length - HEADBOARD_THICKNESS / 2
    headboard = Box((0, head_y, headboard_height / 2), (half_width, HEADBOARD_THICKNESS / 2, headboard_height / 2), 0.0)
    add_box(body, "headboard", headboard, frame_surface)
    bed_half_length = half_length - HEADBOARD_THICKNESS / 2
    bed_y = -HEADBOARD_THICKNESS / 2
    frame = Box((0, bed_y, FRAME_HEIGHT / 2), (half_width, bed_half_length, FRAME_HEIGHT / 2), 0.0)
    add_box(body, "frame", frame, frame_surface)
    mattress_half = (half_width - 0.02, bed_half_length - 0.02, (height - FRAME_HEIGHT) / 2)
    add_box(body, "mattress", Box((0, bed_y, (FRAME_HEIGHT + height) / 2), mattress_half, 0.0), MATTRESS_COLOR)

    add_slot(body, "top", (0, bed_y, height + SLOT_HEIGHT / 2), (mattress_half[0], mattress_half[1], SLOT_HEIGHT / 2))

    return spec
