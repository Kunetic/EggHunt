"""Finds the Stretch 3 robot model and places it in a scene.

The robot comes from MuJoCo Menagerie, Google DeepMind's collection of robot models,
with three changes: firmer fingertips (see firm_up_fingertips), the lift starting raised (see raise_lift_at_start),
and a basket on the back of the base to carry the eggs in (see egghunt.prefabs.robot_basket).
Menagerie is cloned outside this project. Set MENAGERIE_PATH to point at the clone;
without it we look in ~/Projects/MuJoCo/mujoco_menagerie.
"""

import math
import os
from pathlib import Path

import mujoco
import numpy as np

from egghunt.prefabs.robot_basket import attach_robot_basket
from egghunt.robot.stretch_geometry import START_LIFT
from scene_toolkit.scene.rotations import yaw_to_quat
from scene_toolkit.task.task_file import RobotStart

MENAGERIE_ENV_VAR = "MENAGERIE_PATH"
DEFAULT_MENAGERIE_PATH = Path.home() / "Projects" / "MuJoCo" / "mujoco_menagerie"
STRETCH_XML = Path("hello_robot_stretch_3") / "stretch.xml"
ROBOT_PREFIX = "stretch/"  # Put in front of every name in the robot model, like "stretch/lift".
FINGERTIP_JOINTS = ["rubber_left_x", "rubber_left_y", "rubber_right_x", "rubber_right_y"]
FINGERTIP_BODIES = ["rubber_tip_left", "rubber_tip_right"]  # The rubber pads that touch what the gripper holds.
FINGERTIP_STIFFNESS = 10.0  # Newton meters per radian; Menagerie uses 1.
FINGERTIP_ARMATURE = 1e-5  # Extra rotational inertia, so the stiffer springs stay stable.


def find_stretch_xml() -> Path:
    """Return the path to the Stretch 3 model file, or raise if Menagerie can't be found."""

    menagerie = Path(os.environ.get(MENAGERIE_ENV_VAR, DEFAULT_MENAGERIE_PATH))
    stretch_xml = menagerie / STRETCH_XML

    if not stretch_xml.is_file():
        raise FileNotFoundError(f"No Stretch model at {stretch_xml}. Set {MENAGERIE_ENV_VAR} to your Menagerie clone.")

    return stretch_xml


def attach_robot(scene: mujoco.MjSpec, robot_spec: mujoco.MjSpec, start: RobotStart) -> None:
    """Place the robot in the scene at its start position, with its physics settings and its basket."""

    copy_physics_options(robot_spec, scene)
    firm_up_fingertips(robot_spec)
    raise_lift_at_start(robot_spec)
    attach_robot_basket(robot_spec)
    frame = scene.worldbody.add_frame(pos=[start.x, start.y, 0], quat=yaw_to_quat(math.radians(start.rotation)))
    frame.attach_body(robot_spec.body("base_link"), ROBOT_PREFIX, "")


def firm_up_fingertips(robot_spec: mujoco.MjSpec) -> None:
    """Make the rubber fingertip pads stiffer, so a held egg stays put.

    In Menagerie the pads tilt on weak springs. A held egg slowly twists them over, so it
    sags and drops out while the robot drives, and when the gripper opens the twisted pads
    spring back and fling the egg away. The pads weigh only 5 grams, so stiffer springs would
    swing faster than the simulation's time step can follow; the armature slows them down.
    """

    for name in FINGERTIP_JOINTS:
        joint = robot_spec.joint(name)
        joint.stiffness[0] = FINGERTIP_STIFFNESS
        joint.armature = FINGERTIP_ARMATURE


def raise_lift_at_start(robot_spec: mujoco.MjSpec) -> None:
    """Start the robot with its lift at START_LIFT instead of 0, keeping what every lift position means.

    A joint starts at its reference position, where its body sits as placed in the model. So the lift's reference
    goes to START_LIFT, and its body is placed as high as the lift is there: at any position, the lift stays at the
    same height.
    """

    joint, body = robot_spec.joint("joint_lift"), robot_spec.body("link_lift")
    shift = np.zeros(3)
    mujoco.mju_rotVecQuat(shift, np.asarray(joint.axis) * START_LIFT, np.asarray(body.quat))
    body.pos = np.asarray(body.pos) + shift
    joint.ref = START_LIFT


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
