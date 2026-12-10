"""Builds a wardrobe: a tall closed cupboard with two doors that don't open (yet).

The wardrobe stands on the floor around its origin, with its doors facing its own -y side.
The doors are drawn as two panels with a seam between them and a handle each. Its top is a slot ("slot_top").
"""

import mujoco

from scene_toolkit.prefabs.slots import add_slot
from scene_toolkit.scene.shapes import add_box, surface
from scene_toolkit.scene.wall_geometry import Box

DOOR_THICKNESS = 0.02
SEAM = 0.004  # Meters between the two doors.
HANDLE_HALF_SIZE = (0.008, 0.015, 0.12)  # Meters; an upright bar on each door, beside the seam.
SLOT_HEIGHT = 0.3  # Meters of room above the top that things put on it may use.
BODY_COLOR = [0.78, 0.72, 0.64, 1.0]
DOOR_COLOR = [0.86, 0.82, 0.75, 1.0]
HANDLE_COLOR = [0.6, 0.6, 0.62, 1.0]


def build_wardrobe(size: list[float], material: str | None = None) -> mujoco.MjSpec:
    """Build a wardrobe of a given width, depth and height, in meters. A material, when given, covers its body
    and doors."""

    width, depth, height = size
    spec = mujoco.MjSpec()
    body_surface = surface(spec, material, BODY_COLOR)
    door_surface = surface(spec, material, DOOR_COLOR)
    body = spec.worldbody.add_body(name="wardrobe")
    half_width, half_depth = width / 2, depth / 2

    # The closed body behind the doors.
    body_half_depth = half_depth - DOOR_THICKNESS / 2
    add_box(
        body,
        "body",
        Box((0, DOOR_THICKNESS / 2, height / 2), (half_width, body_half_depth, height / 2), 0.0),
        body_surface,
    )

    # Two doors on its front, each with a handle near the seam.
    door_half = ((width - SEAM) / 4, DOOR_THICKNESS / 2, height / 2 - 0.01)
    door_y = -half_depth + DOOR_THICKNESS / 2
    for index, sign in enumerate([-1, 1]):
        door_x = sign * (SEAM / 2 + door_half[0])
        add_box(body, f"door_{index}", Box((door_x, door_y, height / 2), door_half, 0.0), door_surface)
        handle_x = sign * (SEAM / 2 + 0.05)
        handle = Box((handle_x, -half_depth - HANDLE_HALF_SIZE[1], height / 2), HANDLE_HALF_SIZE, 0.0)
        add_box(body, f"handle_{index}", handle, HANDLE_COLOR)

    add_slot(body, "top", (0, 0, height + SLOT_HEIGHT / 2), (half_width, half_depth, SLOT_HEIGHT / 2))

    return spec
