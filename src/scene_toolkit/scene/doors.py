"""Builds the door frames, and the leaves that swing in them, for a layout's door openings.

Every door opening gets a frame: a lining that covers the cut wall inside the opening (two sides and a head),
and a casing around the opening on both faces of the wall. A door with a leaf also gets a leaf on a hinge,
with a lever handle on both faces. The handle turns on its own spring-loaded spindle, so pressing it is
real contact physics. The latch is not modeled: it's an equality constraint that holds the hinge shut,
switched off and on by door_latches.py while the simulation runs.

Each door is one body named after its opening, standing in the opening's middle on the wall's center line:
x runs along the wall from its start, y points to the wall's left side, z up.
Its parts are named "<opening id>/<part>": the leaf body "leaf" on the joint "hinge",
the handle body "lever" on the joint "lever_turn", and the latch "latch".

The leaf hangs flush with the wall face on the side it opens to, hinged at that face. Its hinge angle is 0
when closed, and grows as it opens. Angles are worked out in radians, and handed to MuJoCo in the specification's own angle unit
(degrees, unless the specification says otherwise). The leaf's parent is the frame, which is fixed to the world, so MuJoCo doesn't
let the leaf collide with the frame, the walls, or other fixed things; the hinge's range keeps it in the opening.
"""

import math
from collections.abc import Callable

import mujoco

from scene_toolkit.layout.layout_file import Layout, Opening, Wall
from scene_toolkit.scene.rotations import yaw_to_quat
from scene_toolkit.scene.shapes import add_box
from scene_toolkit.scene.wall_geometry import Box

LINING = 0.02  # Meters; thickness of the boards lining the opening.
CASING_WIDTH = 0.07  # Meters; width of the casing boards around the opening on each wall face.
CASING_THICKNESS = 0.015  # Meters the casing stands out from the wall face.

LEAF_THICKNESS = 0.04  # Meters.
LEAF_GAP = 0.003  # Meters between the leaf and the lining.
FLOOR_GAP = 0.01  # Meters between the leaf's bottom and the floor.
LEAF_DENSITY = 250.0  # Kilograms per cubic meter; a hollow-core door, about 15 kg.
OPEN_RANGE = math.radians(100)  # How far a leaf can swing open.
HINGE_DAMPING = 3.0  # Newton meter seconds per radian; a push swings the leaf smoothly, without bouncing.
HINGE_FRICTION = 0.5  # Newton meters; enough that a leaf stays where it was left.
START_ANGLES = {"closed": 0.0, "ajar": math.radians(10), "open": math.radians(90)}  # By DOOR_STATES.

HANDLE_HEIGHT = 1.0  # Meters above the floor.
HANDLE_INSET = 0.07  # Meters from the leaf's free edge to the spindle.
LEVER_LENGTH = 0.13  # Meters; the lever points from the spindle toward the hinge.
LEVER_STANDOFF = 0.055  # Meters between the leaf face and the lever.
LEVER_RANGE = math.radians(45)  # How far the lever can be pressed down.
LEVER_STIFFNESS = 1.0  # Newton meters per radian; about 0.8 N m turns the lever far enough to pull the latch.
LEVER_PRELOAD = -0.3  # Radians; the spring's rest angle lies past the stop, so the lever rests firmly up.
LEVER_DAMPING = 0.02  # Newton meter seconds per radian.
METAL_DENSITY = 2700.0  # Kilograms per cubic meter; aluminium, so the lever's weight doesn't beat its spring.
ROSE_RADIUS = 0.026  # Meters; the round plate under the lever on each face.
ROSE_THICKNESS = 0.008  # Meters.
LEVER_HALF_SIZE = (0.009, 0.008)  # Meters; half the lever bar's thickness (away from the leaf) and height.
# Meters; half the square neck's side, from the rose to the bar. Thinner than the bar, so their faces don't overlap.
NECK_HALF_SIDE = 0.006

FRAME_COLOR = [0.95, 0.95, 0.93, 1.0]  # Painted white wood.
LEAF_COLOR = [0.93, 0.92, 0.88, 1.0]
HANDLE_COLOR = [0.6, 0.6, 0.62, 1.0]  # Brushed metal.


def add_doors(scene: mujoco.MjSpec, layout: Layout) -> None:
    """Add a frame to every door opening, and a leaf to those that have one."""

    walls = {wall.id: wall for wall in layout.walls}
    for opening in layout.openings:
        if opening.type == "door":
            add_door(scene, layout, walls[opening.wall], opening)


def add_door(scene: mujoco.MjSpec, layout: Layout, wall: Wall, opening: Opening) -> None:
    """Add one door: its frame, and its leaf with the latch holding it shut when it starts latched."""

    body = add_opening_body(scene, layout, wall, opening)
    add_frame(body, opening.width, opening.height, wall.thickness)
    if opening.leaf != "none":
        angle = START_ANGLES[opening.initial_state]
        unit = math.degrees if scene.compiler.degree else float
        add_leaf(body, opening, wall.thickness, angle, unit)

        # The latch holds the hinge at 0. A joint equality holds qpos - qpos0 at its first coefficient,
        # and qpos0 is the starting angle, so the coefficient is minus that angle.
        latch = scene.add_equality(name=f"{opening.id}/latch", type=mujoco.mjtEq.mjEQ_JOINT)
        latch.objtype = mujoco.mjtObj.mjOBJ_JOINT
        latch.name1 = f"{opening.id}/hinge"
        latch.data[0:5] = [-angle, 0, 0, 0, 0]
        latch.active = opening.initial_state == "closed"


def add_opening_body(scene: mujoco.MjSpec, layout: Layout, wall: Wall, opening: Opening) -> mujoco.MjsBody:
    """Add a body named after an opening, in its middle on the wall's center line at its sill, turned along the wall."""

    start, end = layout.wall_ends(wall)
    length = layout.wall_length(wall)
    direction = ((end.x - start.x) / length, (end.y - start.y) / length)
    middle = opening.offset + opening.width / 2
    position = [start.x + direction[0] * middle, start.y + direction[1] * middle, opening.sill]

    return scene.worldbody.add_body(
        name=opening.id, pos=position, quat=yaw_to_quat(math.atan2(direction[1], direction[0]))
    )


def add_frame(
    body: mujoco.MjsBody, width: float, height: float, thickness: float, closed_bottom: bool = False, group: int = 0
) -> None:
    """Add the lining inside the opening and the casing around it on both faces of the wall.

    A door's frame is open at the bottom; a window's is closed, with a lining and casing under it too.
    """

    half_width, half_thickness = width / 2, thickness / 2
    name = body.name

    for index, sign in enumerate([-1, 1]):
        side = Box((sign * (half_width - LINING / 2), 0, height / 2), (LINING / 2, half_thickness, height / 2), 0.0)
        add_box(body, f"{name}/lining_{index}", side, FRAME_COLOR, group)
    head = Box((0, 0, height - LINING / 2), (half_width, half_thickness, LINING / 2), 0.0)
    add_box(body, f"{name}/lining_head", head, FRAME_COLOR, group)
    if closed_bottom:
        bottom = Box((0, 0, LINING / 2), (half_width, half_thickness, LINING / 2), 0.0)
        add_box(body, f"{name}/lining_bottom", bottom, FRAME_COLOR, group)

    # The casing's inner edge lines up with the lining's face, so it covers the joint between lining and wall.
    inner = half_width - LINING
    casing_top = height - LINING + CASING_WIDTH
    casing_bottom = LINING - CASING_WIDTH if closed_bottom else 0.0
    side_half = (CASING_WIDTH / 2, CASING_THICKNESS / 2, (casing_top - casing_bottom) / 2)
    bar_half = (inner + CASING_WIDTH, CASING_THICKNESS / 2, CASING_WIDTH / 2)
    for face_index, face in enumerate([-1, 1]):
        y = face * (half_thickness + CASING_THICKNESS / 2)
        for index, sign in enumerate([-1, 1]):
            side = Box((sign * (inner + CASING_WIDTH / 2), y, (casing_top + casing_bottom) / 2), side_half, 0.0)
            add_box(body, f"{name}/casing_{face_index}_{index}", side, FRAME_COLOR, group)
        head = Box((0, y, casing_top - CASING_WIDTH / 2), bar_half, 0.0)
        add_box(body, f"{name}/casing_{face_index}_head", head, FRAME_COLOR, group)
        if closed_bottom:
            bottom = Box((0, y, casing_bottom + CASING_WIDTH / 2), bar_half, 0.0)
            add_box(body, f"{name}/casing_{face_index}_bottom", bottom, FRAME_COLOR, group)


def add_leaf(
    door: mujoco.MjsBody, opening: Opening, thickness: float, angle: float, unit: Callable[[float], float]
) -> None:
    """Add the leaf on its hinge, turned open by a starting angle, with its lever handle.

    Unit turns radians into the specification's angle unit.

    The leaf's own x runs from the hinge to its free edge; the hinge's axis is chosen so a
    positive angle swings the leaf to the side it opens to.
    """

    clear_half = opening.width / 2 - LINING
    along = 1 if opening.hinged_at_start else -1  # From the hinge toward the free edge, in the door's x.
    side = 1 if opening.swing == "left" else -1  # The side it opens to, in the door's y.
    opens = side * along  # The opening side, in the leaf's own y (the leaf is turned half around when along is -1).

    hinge_position = [-along * clear_half, side * thickness / 2, 0]
    yaw = (0.0 if along == 1 else math.pi) + opens * angle
    leaf = door.add_body(name=f"{door.name}/leaf", pos=hinge_position, quat=yaw_to_quat(yaw))
    leaf.add_joint(
        name=f"{door.name}/hinge",
        type=mujoco.mjtJoint.mjJNT_HINGE,
        axis=[0, 0, opens],
        range=[0, unit(OPEN_RANGE)],
        ref=unit(angle),
        damping=HINGE_DAMPING,
        frictionloss=HINGE_FRICTION,
    )

    # The leaf lies behind its hinge line, flush with the face it opens to.
    leaf_length = 2 * clear_half - 2 * LEAF_GAP
    leaf_height = opening.height - LINING - LEAF_GAP - FLOOR_GAP
    middle_y = -opens * LEAF_THICKNESS / 2
    panel = Box(
        (LEAF_GAP + leaf_length / 2, middle_y, FLOOR_GAP + leaf_height / 2),
        (leaf_length / 2, LEAF_THICKNESS / 2, leaf_height / 2),
        0.0,
    )
    add_box(leaf, f"{door.name}/panel", panel, LEAF_COLOR)
    leaf.geoms[0].density = LEAF_DENSITY

    spindle = (LEAF_GAP + leaf_length - HANDLE_INSET, middle_y, min(HANDLE_HEIGHT, leaf_height - 0.1))
    add_handle(leaf, door.name, spindle, unit)


def add_handle(
    leaf: mujoco.MjsBody, name: str, spindle: tuple[float, float, float], unit: Callable[[float], float]
) -> None:
    """Add a rose on each face of the leaf, and the lever handle on a spring-loaded spindle through it.

    The lever points toward the hinge; pressing its end down turns the spindle up to LEVER_RANGE.
    """

    x, y, z = spindle
    half_leaf = LEAF_THICKNESS / 2
    for index, face in enumerate([-1, 1]):
        leaf.add_geom(
            name=f"{name}/rose_{index}",
            type=mujoco.mjtGeom.mjGEOM_CYLINDER,
            pos=[x, y + face * (half_leaf + ROSE_THICKNESS / 2), z],
            quat=[math.sqrt(0.5), math.sqrt(0.5), 0, 0],  # The cylinder's axis along the leaf's y.
            size=[ROSE_RADIUS, ROSE_THICKNESS / 2, 0],
            rgba=HANDLE_COLOR,
            density=METAL_DENSITY,
        )

    lever = leaf.add_body(name=f"{name}/lever", pos=[x, y, z])
    # Turning about -y moves the lever's end, which lies toward -x, down.
    lever.add_joint(
        name=f"{name}/lever_turn",
        type=mujoco.mjtJoint.mjJNT_HINGE,
        axis=[0, -1, 0],
        range=[0, unit(LEVER_RANGE)],
        stiffness=LEVER_STIFFNESS,
        springref=unit(LEVER_PRELOAD),
        damping=LEVER_DAMPING,
    )
    bar_thickness, bar_height = LEVER_HALF_SIZE
    # The neck runs from halfway into the rose to just inside the bar, so its ends stay hidden.
    neck_start = half_leaf + ROSE_THICKNESS / 2
    neck_end = half_leaf + LEVER_STANDOFF - bar_thickness + 0.001
    for index, face in enumerate([-1, 1]):
        neck = Box(
            (0, face * (neck_start + neck_end) / 2, 0),
            (NECK_HALF_SIDE, (neck_end - neck_start) / 2, NECK_HALF_SIDE),
            0.0,
        )
        add_box(lever, f"{name}/neck_{index}", neck, HANDLE_COLOR)
        bar = Box(
            (0.01 - LEVER_LENGTH / 2, face * (half_leaf + LEVER_STANDOFF), 0),
            (LEVER_LENGTH / 2, bar_thickness, bar_height),
            0.0,
        )
        add_box(lever, f"{name}/lever_{index}", bar, HANDLE_COLOR)
    for geom in lever.geoms:
        geom.density = METAL_DENSITY
