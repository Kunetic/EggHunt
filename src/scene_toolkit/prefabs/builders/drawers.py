"""Builds drawers that slide out of a cabinet-like frame, for the cabinet and the kitchen counter.

Each drawer is a hollow box with a bar handle on its front, on a slide joint. The handle's bar stands off
the front on two posts, with room behind it for a hand gripping the bar. A drawer is a child
of the frame, so MuJoCo doesn't let the two collide, and the drawer can't jam.
A drawer is named "drawer_<n>", its handle bar "drawer_<n>_handle" and its front "drawer_<n>_front", which is how
a robot finds it. The slot inside it is "slot_drawer_<n>".
"""

import mujoco

from scene_toolkit.prefabs.slots import add_slot
from scene_toolkit.scene.shapes import Surface, add_box
from scene_toolkit.scene.wall_geometry import Box

PANEL = 0.018  # Meters; thickness of the frame's boards and the drawer fronts.
DRAWER_WALL = 0.01  # Meters; thickness of a drawer's bottom, sides and back.
# Meters from a drawer's face back to the front of the slot inside it: the front panel, and a wall's thickness, since
# the slot keeps that far from every side.
SLOT_BEHIND_FACE = PANEL + DRAWER_WALL
GAP = 0.003  # Meters between a drawer and the frame or the next drawer.
DRAWER_SIDE_DROP = 0.02  # Meters the drawer's sides stay below its front, so it doesn't rub the one above.
OPENING_SHARE = 0.9  # How far a drawer can slide out, as a share of the cabinet's depth, like full-extension slides.
DRAWER_DAMPING = 40.0  # Newton seconds per meter; a 20 N pull opens a drawer at about 0.5 m/s, like a hand would.
DRAWER_FRICTION = 0.5  # Newtons; a little resistance, so a drawer stays where it was left.
HANDLE_HALF_SIZE = (0.06, 0.006, 0.008)  # Meters; the handle's bar across the drawer front.
HANDLE_GAP = 0.05  # Meters between the drawer front and the back of the handle's bar.
HANDLE_POST_HALF_WIDTH = 0.006  # Meters; half the width of the posts that hold the bar at its ends.
WOOD_DENSITY = 500.0  # Kilograms per cubic meter; MuJoCo's default is water, much too heavy for a drawer.

FRONT_COLOR = [0.9, 0.86, 0.78, 1.0]
HANDLE_COLOR = [0.6, 0.6, 0.62, 1.0]  # Brushed metal.


def add_drawer(
    cabinet: mujoco.MjsBody,
    number: int,
    width: float,
    depth: float,
    drawer_height: float,
    middle_z: float,
    middle_x: float = 0.0,
    front: Surface = FRONT_COLOR,
) -> None:
    """Add one drawer, closed, with its front flush with the cabinet's front.

    Width is the cabinet's (or the unit's) outer width, whose side panels the drawer fits between.
    The drawer's own origin is the middle of its front face. Front is the front panel's color or material.
    """

    name = f"drawer_{number}"
    body = cabinet.add_body(name=name, pos=[middle_x, -depth / 2, middle_z])
    body.add_joint(
        name=f"{name}_slide",
        type=mujoco.mjtJoint.mjJNT_SLIDE,
        axis=[0, -1, 0],
        range=[0, OPENING_SHARE * depth],
        damping=DRAWER_DAMPING,
        frictionloss=DRAWER_FRICTION,
    )

    # The front panel fills the opening, less a small gap all round, and carries the handle.
    front_half = (width / 2 - PANEL - GAP, PANEL / 2, drawer_height / 2 - GAP)
    add_box(body, f"{name}_front", Box((0, PANEL / 2, 0), front_half, 0.0), front)
    add_handle(body, name)

    add_drawer_box(body, name, width, depth, drawer_height)

    # Give the drawer the weight of wood instead of water.
    for geom in body.geoms:
        geom.density = WOOD_DENSITY


def add_handle(body: mujoco.MjsBody, name: str) -> None:
    """Add a bar handle to a drawer's front: a bar across, standing off the front on a post at each end.

    The bar is named "<drawer>_handle", so a robot can find it.
    """

    bar_x, bar_y, bar_z = HANDLE_HALF_SIZE
    bar = Box((0, -HANDLE_GAP - bar_y, 0), HANDLE_HALF_SIZE, 0.0)
    add_box(body, f"{name}_handle", bar, HANDLE_COLOR)

    for index, sign in enumerate([-1, 1]):
        post_x = sign * (bar_x - HANDLE_POST_HALF_WIDTH)
        post = Box((post_x, -HANDLE_GAP / 2, 0), (HANDLE_POST_HALF_WIDTH, HANDLE_GAP / 2, bar_z), 0.0)
        add_box(body, f"{name}_handle_post_{index}", post, HANDLE_COLOR)


def add_drawer_box(body: mujoco.MjsBody, name: str, width: float, depth: float, drawer_height: float) -> None:
    """Add the hollow box behind a drawer's front: a bottom, two sides and a back, with a slot inside."""

    # The box fits inside the frame, between the front panel and the cabinet's back.
    half_width = width / 2 - PANEL - GAP
    box_depth = depth - 2 * PANEL - GAP
    middle_y = PANEL + box_depth / 2
    box_height = drawer_height - 2 * GAP - DRAWER_SIDE_DROP
    bottom_z = -drawer_height / 2 + GAP
    half_wall = DRAWER_WALL / 2

    bottom = Box((0, middle_y, bottom_z + half_wall), (half_width, box_depth / 2, half_wall), 0.0)
    add_box(body, f"{name}_bottom", bottom, FRONT_COLOR)
    wall_z = bottom_z + box_height / 2
    for index, sign in enumerate([-1, 1]):
        side = Box((sign * (half_width - half_wall), middle_y, wall_z), (half_wall, box_depth / 2, box_height / 2), 0.0)
        add_box(body, f"{name}_side_{index}", side, FRONT_COLOR)
    back = Box((0, PANEL + box_depth - half_wall, wall_z), (half_width, half_wall, box_height / 2), 0.0)
    add_box(body, f"{name}_back", back, FRONT_COLOR)

    # The room inside, above the bottom and between the walls.
    inner_height = box_height - DRAWER_WALL
    inner_half = (half_width - DRAWER_WALL, box_depth / 2 - DRAWER_WALL, inner_height / 2)
    add_slot(body, name, (0, middle_y, bottom_z + DRAWER_WALL + inner_height / 2), inner_half)
