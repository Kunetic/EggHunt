"""Fills the world state straight from the simulation.

This gives the controllers exact positions, which a real robot wouldn't have.
It lets us build and test the controllers first, and add sensing later.
"""

import math

import mujoco

from egghunt.robot.stretch_model import ROBOT_PREFIX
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

    return WorldState(time=data.time, robot=read_robot_state(data), objects=objects, floor_map=floor_map)


def read_robot_state(data: mujoco.MjData) -> RobotState:
    """Read where the robot is and how its joints stand."""

    base = data.body(f"{ROBOT_PREFIX}base_link")

    return RobotState(
        x=float(base.xpos[0]),
        y=float(base.xpos[1]),
        yaw=quat_to_yaw(base.xquat),
        lift=float(data.joint(f"{ROBOT_PREFIX}joint_lift").qpos[0]),
        arm=float(data.tendon(f"{ROBOT_PREFIX}extend").length[0]),
        gripper=float(data.joint(f"{ROBOT_PREFIX}joint_gripper_slide").qpos[0]),
        grasp_point=tuple(float(value) for value in data.body(f"{ROBOT_PREFIX}link_grasp_center").xpos),
    )


def quat_to_yaw(quat) -> float:
    """Return the turn around the vertical axis of a rotation quaternion (w, x, y, z), in radians."""

    w, x, y, z = quat

    return math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
