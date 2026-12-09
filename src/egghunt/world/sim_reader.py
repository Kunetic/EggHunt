"""Fills the world state straight from the simulation.

This gives the controllers exact positions, which a real robot wouldn't have.
It lets us build and test the controllers first, and add sensing later.
"""

import math

import mujoco
import numpy as np

from egghunt.prefabs.robot_basket import BODY_NAME as ROBOT_BASKET
from egghunt.robot.stretch_model import FINGERTIP_BODIES, ROBOT_PREFIX
from egghunt.world.floor_map import FloorMap
from egghunt.world.world_state import DoorState, DrawerState, ObjectState, RobotState, WorldState
from scene_toolkit.scene.door_latches import DoorLatch, find_door_latches, is_latched

# Meters from the middle of a lever toward its end, where the robot presses it, about 7 cm from the spindle: far
# enough out to turn it easily, with room before the end, since the hand slides out along the lever as it tips.
LEVER_PRESS_SHIFT = 0.015
LEVEL_AXIS_MIN = 0.1  # Of a body's z axis, at least this much must lie level for it to count as its long axis.


def read_long_axis(data: mujoco.MjData, body: str) -> tuple[float, float]:
    """Return the level unit direction of a body's own z axis, which an egg is long along (see prefabs/egg.py),
    or (1, 0) when that axis stands nearly upright."""

    axis_x, axis_y = data.body(body).xmat[2], data.body(body).xmat[5]
    length = math.hypot(axis_x, axis_y)
    if length < LEVEL_AXIS_MIN:
        return 1.0, 0.0

    return float(axis_x / length), float(axis_y / length)


def read_world_state(
    model: mujoco.MjModel, data: mujoco.MjData, tracked: dict[str, str], floor_map: FloorMap | None = None
) -> WorldState:
    """Read the robot, the tracked objects, the doors and the drawers from the simulation.

    tracked maps each object's body name to its kind, for example {"egg1": "egg"}.
    The floor map doesn't change, so it's built once (see floor_map.py) and passed in.
    """

    objects = [
        ObjectState(name, kind, tuple(data.body(name).xpos), read_long_axis(data, name))
        for name, kind in tracked.items()
    ]
    robot = read_robot_state(data, read_holding(model, data, tracked))
    doors = tuple(read_door(model, data, latch) for latch in find_door_latches(model))

    drawers = tuple(read_drawer(model, data, body, joint, handle) for body, joint, handle in find_drawers(model))

    return WorldState(time=data.time, robot=robot, objects=objects, floor_map=floor_map, doors=doors, drawers=drawers)


def find_drawers(model: mujoco.MjModel) -> list[tuple[int, int, int]]:
    """Return the drawers in the model, as (body, slide joint, handle bar geom) ids.

    A drawer is a body on one slide joint with a geom named after it plus "_handle", like a cabinet's drawers.
    """

    drawers = []
    for body in range(model.nbody):
        if model.body_jntnum[body] != 1:
            continue
        joint = model.body_jntadr[body]
        handle = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, f"{model.body(body).name}_handle")
        if model.jnt_type[joint] == mujoco.mjtJoint.mjJNT_SLIDE and handle >= 0:
            drawers.append((body, joint, handle))

    return drawers


def read_drawer(model: mujoco.MjModel, data: mujoco.MjData, body: int, joint: int, handle: int) -> DrawerState:
    """Read a drawer, as scene_toolkit's cabinet builds it.

    The drawer's body sits in the middle of its front's outer face, and the "<drawer>_front" geom is the front panel.
    """

    pull = data.xaxis[joint][:2] / np.linalg.norm(data.xaxis[joint][:2])
    front = data.xpos[body]
    bar = data.geom_xpos[handle]
    panel = model.geom(f"{model.body(body).name}_front").id

    return DrawerState(
        id=model.body(body).name,
        handle=(float(bar[0]), float(bar[1]), float(bar[2])),
        pull=(float(pull[0]), float(pull[1])),
        opening=float(data.qpos[model.jnt_qposadr[joint]]),
        max_opening=float(model.jnt_range[joint][1]),
        front=(float(front[0]), float(front[1])),
        top=float(data.geom_xpos[panel][2] + model.geom_size[panel][2]),
        half_width=float(model.geom_size[panel][0]),
    )


def read_door(model: mujoco.MjModel, data: mujoco.MjData, latch: DoorLatch) -> DoorState:
    """Read a door with a leaf, as scene_toolkit's doors.py builds it.

    The leaf's body sits on the hinge, and the door's own body in the middle of the doorway, turned along the wall.
    """

    hinge = data.body(f"{latch.name}/leaf").xpos
    middle = data.body(latch.name).xpos
    along_wall = data.body(latch.name).xmat.reshape(3, 3)[:, 0]

    # The shut leaf reaches from the hinge past the doorway's middle, as far again as the hinge lies before it.
    # The hinge sits on a face of the wall, so only its distance along the wall counts.
    toward_free = along_wall[:2] * (1 if (middle[:2] - hinge[:2]) @ along_wall[:2] > 0 else -1)
    half_width = abs((middle[:2] - hinge[:2]) @ along_wall[:2])
    free_edge = hinge[:2] + toward_free * 2 * half_width

    # A positive hinge angle turns the shut leaf, which points toward the free edge, about the hinge's axis.
    axis = data.xaxis[model.joint(f"{latch.name}/hinge").id]
    opens_to = np.cross(axis, [*toward_free, 0.0])[:2]

    return DoorState(
        id=latch.name,
        hinge=(float(hinge[0]), float(hinge[1])),
        free_edge=(float(free_edge[0]), float(free_edge[1])),
        opens_to=(float(opens_to[0]), float(opens_to[1])),
        angle=float(data.qpos[latch.hinge]),
        latched=is_latched(data, latch),
        levers=tuple(read_lever(model, data, latch.name, face) for face in (0, 1)),
    )


def read_lever(model: mujoco.MjModel, data: mujoco.MjData, door: str, face: int) -> tuple[float, float, float]:
    """Return the spot to press on one face's lever, a little past its middle toward its end, with the lever at rest.

    The lever turns down while it's pressed; the spot stays where the lever rests, so heights worked out
    from it, like the hand's height for clearing the lever, don't sink while the lever is held down.
    """

    # At rest the lever lies along the leaf, pointing along the leaf's -x from its spindle.
    spindle = data.body(f"{door}/lever").xpos
    leaf_turn = data.body(f"{door}/leaf").xmat.reshape(3, 3)
    spot = spindle + leaf_turn @ (model.geom(f"{door}/lever_{face}").pos - [LEVER_PRESS_SHIFT, 0.0, 0.0])

    return float(spot[0]), float(spot[1]), float(spot[2])


def read_robot_state(data: mujoco.MjData, holding: str | None) -> RobotState:
    """Read where the robot is and how its joints stand.

    holding is the object between the fingertips, as read_holding found it.
    """

    base = data.body(f"{ROBOT_PREFIX}base_link")

    return RobotState(
        x=float(base.xpos[0]),
        y=float(base.xpos[1]),
        yaw=quat_to_yaw(base.xquat),
        lift=float(data.joint(f"{ROBOT_PREFIX}joint_lift").qpos[0]),
        arm=float(data.tendon(f"{ROBOT_PREFIX}extend").length[0]),
        gripper=float(data.joint(f"{ROBOT_PREFIX}joint_gripper_slide").qpos[0]),
        grasp_point=tuple(float(value) for value in data.body(f"{ROBOT_PREFIX}link_grasp_center").xpos),
        holding=holding,
        basket_floor=tuple(float(value) for value in data.body(f"{ROBOT_PREFIX}{ROBOT_BASKET}").xpos),
        wrist_yaw=float(data.joint(f"{ROBOT_PREFIX}joint_wrist_yaw").qpos[0]),
    )


def read_holding(model: mujoco.MjModel, data: mujoco.MjData, tracked: dict[str, str]) -> str | None:
    """Return the tracked object that touches both fingertip pads, or None when there is none.

    Touching both pads means the object is squeezed between them, so the robot holds it.
    """

    pads = {model.body(f"{ROBOT_PREFIX}{name}").id for name in FINGERTIP_BODIES}
    tracked_bodies = {model.body(name).id: name for name in tracked}

    # Collect, for each tracked object, which pads it touches.
    touched_pads = {name: set() for name in tracked}
    for geom1, geom2 in zip(data.contact.geom1, data.contact.geom2):
        body1, body2 = model.geom_bodyid[geom1], model.geom_bodyid[geom2]
        for item, other in ((body1, body2), (body2, body1)):
            if item in tracked_bodies and other in pads:
                touched_pads[tracked_bodies[item]].add(other)

    return next((name for name, touched in touched_pads.items() if touched == pads), None)


def quat_to_yaw(quat) -> float:
    """Return the turn around the vertical axis of a rotation quaternion (w, x, y, z), in radians."""

    w, x, y, z = quat

    return math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
