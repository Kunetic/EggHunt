"""Builds a MuJoCo scene from a layout.

It takes a layout (walls, doors, windows, furniture) and the robot model,
and returns a MuJoCo model specification (MjSpec) ready to compile.
Walls with doors and windows are cut into boxes by wall_geometry.
"""

import math
from collections import Counter

import mujoco

from egghunt.layout.layout_file import Furniture, Layout, RobotStart
from egghunt.scene.wall_geometry import Box, Gap, calculate_wall_boxes

FLOOR_MARGIN = 1.0  # Meters of extra floor around the outermost walls.
TABLE_TOP_THICKNESS = 0.04
TABLE_LEG_WIDTH = 0.05
ROBOT_PREFIX = "stretch/"

WALL_COLOR = [0.85, 0.85, 0.82, 1.0]
WOOD_COLOR = [0.55, 0.38, 0.22, 1.0]


def build_scene(layout: Layout, robot_spec: mujoco.MjSpec) -> mujoco.MjSpec:
    """Turn a layout into a MuJoCo scene with the robot standing in it."""

    scene = mujoco.MjSpec()
    scene.modelname = "egghunt"

    copy_physics_options(robot_spec, scene)
    add_floor_and_light(scene, layout)
    add_walls(scene, layout)
    add_corner_posts(scene, layout)
    add_furniture(scene, layout.furniture)
    attach_robot(scene, robot_spec, layout.robot_start)

    return scene


def copy_physics_options(robot_spec: mujoco.MjSpec, scene: mujoco.MjSpec) -> None:
    """Give the scene the robot's physics settings.

    Attaching a robot keeps the scene's own settings, so without this the robot
    would lose the solver settings its model was tuned with.
    """

    robot_options, scene_options = robot_spec.option, scene.option
    scene_options.integrator = robot_options.integrator
    scene_options.cone = robot_options.cone
    scene_options.impratio = robot_options.impratio
    scene_options.noslip_iterations = robot_options.noslip_iterations
    scene_options.enableflags = robot_options.enableflags
    scene_options.disableflags = robot_options.disableflags


def add_floor_and_light(scene: mujoco.MjSpec, layout: Layout) -> None:
    """Add a checkered floor under the whole layout and a light shining down on it."""

    # Find the middle and size of the area the walls and the robot cover.
    xs = [node.x for node in layout.nodes.values()] + [layout.robot_start.x]
    ys = [node.y for node in layout.nodes.values()] + [layout.robot_start.y]
    center_x, center_y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    half_x = (max(xs) - min(xs)) / 2 + FLOOR_MARGIN
    half_y = (max(ys) - min(ys)) / 2 + FLOOR_MARGIN

    # A checker texture makes it easy to see the robot move.
    scene.add_texture(
        name="floor_grid",
        type=mujoco.mjtTexture.mjTEXTURE_2D,
        builtin=mujoco.mjtBuiltin.mjBUILTIN_CHECKER,
        rgb1=[0.45, 0.45, 0.45],
        rgb2=[0.5, 0.5, 0.5],
        width=512,
        height=512,
    )
    floor_material = scene.add_material(name="floor", texrepeat=[2, 2], texuniform=True)
    floor_material.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "floor_grid"

    scene.worldbody.add_geom(
        name="floor",
        type=mujoco.mjtGeom.mjGEOM_PLANE,
        pos=[center_x, center_y, 0],
        size=[half_x, half_y, 0.1],
        material="floor",
    )
    scene.worldbody.add_light(
        pos=[center_x, center_y, 4], dir=[0, 0, -1], type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL
    )


def add_walls(scene: mujoco.MjSpec, layout: Layout) -> None:
    """Add every wall, with holes where its doors and windows are."""

    for wall in layout.walls:
        start, end = layout.wall_ends(wall)
        gaps = [
            Gap(start=opening.offset, end=opening.offset + opening.width, bottom=opening.sill, top=opening.sill + opening.height)
            for opening in layout.openings_in(wall)
        ]

        boxes = calculate_wall_boxes((start.x, start.y), (end.x, end.y), wall.thickness, wall.height, gaps)
        for index, box in enumerate(boxes):
            add_box(scene.worldbody, f"{wall.id}_{index}", box, WALL_COLOR)


def add_corner_posts(scene: mujoco.MjSpec, layout: Layout) -> None:
    """Fill the corners where walls meet.

    Walls end exactly at their nodes, which leaves a notch at outside corners.
    A square post at every shared node fills it.
    """

    # Count how many walls use each node.
    wall_count = Counter(node_id for wall in layout.walls for node_id in (wall.start, wall.end))

    for node_id, count in wall_count.items():
        if count < 2:
            continue

        # Size the post to the thickest and tallest wall that meets here.
        walls = [wall for wall in layout.walls if node_id in (wall.start, wall.end)]
        half_width = max(wall.thickness for wall in walls) / 2
        height = max(wall.height for wall in walls)

        node = layout.nodes[node_id]
        post = Box(center=(node.x, node.y, height / 2), half_size=(half_width, half_width, height / 2), yaw=0.0)
        add_box(scene.worldbody, f"post_{node_id}", post, WALL_COLOR)


def add_furniture(scene: mujoco.MjSpec, furniture: list[Furniture]) -> None:
    """Add every piece of furniture as a fixed body.

    Tables get a top and four legs, so things can be hidden underneath.
    Other furniture types are plain boxes for now.
    """

    for piece in furniture:
        width, depth, height = piece.size
        body = scene.worldbody.add_body(
            name=piece.id, pos=[piece.x, piece.y, 0], quat=yaw_to_quat(math.radians(piece.rotation))
        )

        if piece.type == "table":
            add_table_parts(body, piece.id, width, depth, height)
        else:
            block = Box(center=(0, 0, height / 2), half_size=(width / 2, depth / 2, height / 2), yaw=0.0)
            add_box(body, f"{piece.id}_block", block, WOOD_COLOR)


def add_table_parts(body: mujoco.MjsBody, name: str, width: float, depth: float, height: float) -> None:
    """Build a table from a top and four legs, standing around the body's origin."""

    # The top sits at the full table height.
    top_half = (width / 2, depth / 2, TABLE_TOP_THICKNESS / 2)
    add_box(body, f"{name}_top", Box((0, 0, height - TABLE_TOP_THICKNESS / 2), top_half, 0.0), WOOD_COLOR)

    # One leg under each corner of the top.
    leg_height = height - TABLE_TOP_THICKNESS
    leg_half = (TABLE_LEG_WIDTH / 2, TABLE_LEG_WIDTH / 2, leg_height / 2)
    corner_x, corner_y = width / 2 - TABLE_LEG_WIDTH / 2, depth / 2 - TABLE_LEG_WIDTH / 2
    for index, (sign_x, sign_y) in enumerate([(1, 1), (1, -1), (-1, 1), (-1, -1)]):
        leg = Box((sign_x * corner_x, sign_y * corner_y, leg_height / 2), leg_half, 0.0)
        add_box(body, f"{name}_leg_{index}", leg, WOOD_COLOR)


def attach_robot(scene: mujoco.MjSpec, robot_spec: mujoco.MjSpec, start: RobotStart) -> None:
    """Place the robot in the scene at its start position.

    All robot names get the prefix "stretch/", for example "stretch/forward".
    """

    frame = scene.worldbody.add_frame(pos=[start.x, start.y, 0], quat=yaw_to_quat(math.radians(start.rotation)))
    frame.attach_body(robot_spec.body("base_link"), ROBOT_PREFIX, "")


def add_box(body: mujoco.MjsBody, name: str, box: Box, color: list[float]) -> None:
    """Add a box shape to a body."""

    body.add_geom(
        name=name,
        type=mujoco.mjtGeom.mjGEOM_BOX,
        pos=list(box.center),
        quat=yaw_to_quat(box.yaw),
        size=list(box.half_size),
        rgba=color,
    )


def yaw_to_quat(yaw: float) -> list[float]:
    """Return the rotation quaternion for turning around the vertical axis.

    Yaw is in radians.
    """

    return [math.cos(yaw / 2), 0.0, 0.0, math.sin(yaw / 2)]
