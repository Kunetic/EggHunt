"""Finishes a layout's rooms: a floor for each room, and paint or wallpaper on the walls around it.

Each room picks a floor material and a wall material for its kind (see visual_settings.py).
- A room's floor is a flat plane over each of its rectangles, just above the ground. Rooms reach to the middle of
  their walls, so two rooms' floors meet under the doorway between them.
- Each side of a wall that faces a room gets a thin layer in that room's wall material, cut around the wall's doors
  and windows like the wall itself. The layer is turned to face into the room, because a texture only covers the
  side of a box its z axis points to. The outsides of outer walls keep the walls' own color.
  Walls end at their nodes, where a square post fills the corner (see scene_builder.py). At an outside corner the
  layer reaches on over the post, so the layers of the two walls meet at the corner's edge.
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
STRAIGHT = 0.5  # Cosine above which another wall counts as heading the same way.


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
    along = ((end.x - start.x) / length, (end.y - start.y) / length)
    facing = (-along[1] * side, along[0] * side)  # Away from the wall, on the layer's side.
    shift = (wall.thickness + LAYER_THICKNESS) / 2
    before = corner_reach(layout, wall, wall.start, (-along[0], -along[1]), facing)
    after = corner_reach(layout, wall, wall.end, along, facing)
    gaps = [
        Gap(
            before + opening.offset,
            before + opening.offset + opening.width,
            opening.sill,
            opening.sill + opening.height,
        )
        for opening in layout.openings_in(wall)
    ]
    boxes = calculate_wall_boxes(
        (start.x - along[0] * before + facing[0] * shift, start.y - along[1] * before + facing[1] * shift),
        (end.x + along[0] * after + facing[0] * shift, end.y + along[1] * after + facing[1] * shift),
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


def corner_reach(
    layout: Layout, wall: Wall, node_id: str, outward: tuple[float, float], facing: tuple[float, float]
) -> float:
    """Return how far a wall's layer reaches past one of its nodes: over the corner post at an outside corner,
    else not at all.

    It's an outside corner when other walls meet there, but none goes off toward the layer's side or carries
    straight on; there the layer would run into another wall, or over another wall's layer.
    """

    others = [other for other in layout.walls if other.id != wall.id and node_id in (other.start, other.end)]
    for other in others:
        start, end = layout.wall_ends(other)
        length = layout.wall_length(other)
        direction = ((end.x - start.x) / length, (end.y - start.y) / length)
        if other.end == node_id:
            direction = (-direction[0], -direction[1])  # Away from the node.
        toward_side = direction[0] * facing[0] + direction[1] * facing[1]
        straight_on = direction[0] * outward[0] + direction[1] * outward[1]
        if toward_side > STRAIGHT or straight_on > STRAIGHT:
            return 0.0

    if not others:
        return 0.0

    return max(other.thickness for other in [wall, *others]) / 2 + LAYER_THICKNESS
