"""Fills the world state straight from the simulation.

This gives the controllers exact positions, which a real robot wouldn't have.
It lets us build and test the controllers first, and add sensing later.
"""

import math

import mujoco

from egghunt.robot.stretch_model import FINGERTIP_BODIES, ROBOT_PREFIX
from egghunt.world.floor_map import FloorMap
from egghunt.world.world_state import ObjectState, RobotState, WorldState


def read_world_state(
    model: mujoco.MjModel, data: mujoco.MjData, tracked: dict[str, str], floor_map: FloorMap | None = None
) -> WorldState:
    """Read the robot and the tracked objects from the simulation.

    tracked maps each object's body name to its kind, for example {"egg1": "egg"}.
    The floor map doesn't change, so it's built once (see floor_map.py) and passed in.
    """

    objects = [ObjectState(name, kind, tuple(data.body(name).xpos)) for name, kind in tracked.items()]
    robot = read_robot_state(data, read_holding(model, data, tracked))

    return WorldState(time=data.time, robot=robot, objects=objects, floor_map=floor_map)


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
