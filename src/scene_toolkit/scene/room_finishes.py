"""Finishes a layout's rooms: a floor for each room, and paint or wallpaper on the walls around it.

Each room picks a floor material and a wall material for its kind (see visual_settings.py).
- A room's floor is a flat plane over each of its rectangles, just above the ground. Rooms reach to the middle of
  their walls, so two rooms' floors meet under the doorway between them.
- Each side of a wall that faces a room gets a thin layer in that room's wall material, cut around the wall's doors
  and windows like the wall itself. The layer is turned to face into the room, because a texture only covers the
  side of a box its z axis points to. The outsides of outer walls keep the walls' own color.
Floors and wall layers are only there to be seen: nothing collides with them, and they're in the floor's and the
walls' geom groups.
"""

import math

import mujoco

from scene_toolkit.layout.layout_file import Layout, Room, Wall
from scene_toolkit.scene.materials import MaterialLibrary
from scene_toolkit.scene.rotations import yaw_roll_to_quat
from scene_toolkit.scene.visual_settings import SceneVisuals
from scene_toolkit.scene.wall_geometry import Gap, calculate_wall_boxes

FLOOR_LIFT = 0.001  # Meters a room's floor lies above the ground, so the two don't flicker.
LAYER_THICKNESS = 0.002  # Meters; paint or wallpaper on a wall.
PROBE = 0.05  # Meters past a wall's face where its middle is checked for a room.


def add_room_floors(scene: mujoco.MjSpec, layout: Layout, visuals: SceneVisuals, library: MaterialLibrary) -> None:
    """Add each room's floor, in the material its kind picks."""

    for room in layout.rooms:
        material = visuals.materials.pick(visuals.materials.floor, room.kind, visuals.seed, f"{room.id}/floor")
        if material is None:
            continue
        library.add_to(scene, material)
        for index, (x0, y0, x1, y1) in enumerate(room.parts):
            scene.worldbody.add_geom(
                name=f"floor_{room.id}_{index}",
                type=mujoco.mjtGeom.mjGEOM_PLANE,
                pos=[(x0 + x1) / 2, (y0 + y1) / 2, FLOOR_LIFT],
                size=[(x1 - x0) / 2, (y1 - y0) / 2, 0.1],
                material=material,
                contype=0,
                conaffinity=0,
            )


def add_wall_finishes(
    scene: mujoco.MjSpec, layout: Layout, visuals: SceneVisuals, library: MaterialLibrary, group: int
) -> None:
    """Cover each wall side that faces a room in the material that room's kind picks for its walls."""

    for wall in layout.walls:
        for side in (1, -1):  # The wall's left side, then its right side.
            room = room_beside(layout, wall, side)
            if room is None:
                continue
            material = visuals.materials.pick(visuals.materials.wall, room.kind, visuals.seed, f"{room.id}/wall")
            if material is not None:
                library.add_to(scene, material)
                add_layer(scene, layout, wall, side, material, group)


def room_beside(layout: Layout, wall: Wall, side: int) -> Room | None:
    """Return the room on one side of a wall (1 for its left, -1 for its right), or None when it's outside."""

    start, end = layout.wall_ends(wall)
    length = layout.wall_length(wall)
    left = (-(end.y - start.y) / length, (end.x - start.x) / length)
    reach = side * (wall.thickness / 2 + PROBE)
    x, y = (start.x + end.x) / 2 + left[0] * reach, (start.y + end.y) / 2 + left[1] * reach

    return next((room for room in layout.rooms if room.contains(x, y)), None)


def add_layer(scene: mujoco.MjSpec, layout: Layout, wall: Wall, side: int, material: str, group: int) -> None:
    """Add a thin layer over one side of a wall, cut around its doors and windows, facing away from the wall."""

    start, end = layout.wall_ends(wall)
    length = layout.wall_length(wall)
    shift = side * (wall.thickness + LAYER_THICKNESS) / 2
    left = (-(end.y - start.y) / length * shift, (end.x - start.x) / length * shift)
    gaps = [
        Gap(opening.offset, opening.offset + opening.width, opening.sill, opening.sill + opening.height)
        for opening in layout.openings_in(wall)
    ]
    boxes = calculate_wall_boxes(
        (start.x + left[0], start.y + left[1]),
        (end.x + left[0], end.y + left[1]),
        LAYER_THICKNESS,
        wall.height,
        gaps,
    )

    # Rolling a quarter turn around the wall's length turns the box's z axis to face the wall's side,
    # so its half sizes swap height and thickness.
    roll = -side * math.pi / 2
    name = "left" if side == 1 else "right"
    for index, box in enumerate(boxes):
        along, across, up = box.half_size
        scene.worldbody.add_geom(
            name=f"{wall.id}_{name}_finish_{index}",
            type=mujoco.mjtGeom.mjGEOM_BOX,
            pos=list(box.center),
            quat=yaw_roll_to_quat(box.yaw, roll),
            size=[along, up, across],
            material=material,
            group=group,
            contype=0,
            conaffinity=0,
        )
