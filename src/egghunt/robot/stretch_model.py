"""Finds the Stretch 3 robot model and places it in a scene.

The robot comes unchanged from MuJoCo Menagerie, Google DeepMind's collection of robot models.
Menagerie is cloned outside this project. Set MENAGERIE_PATH to point at the clone;
without it we look in ~/Projects/mujoco_menagerie.
"""

import math
import os
from pathlib import Path

import mujoco

from egghunt.scene.scene_builder import yaw_to_quat
from egghunt.task.task_file import RobotStart

MENAGERIE_ENV_VAR = "MENAGERIE_PATH"
DEFAULT_MENAGERIE_PATH = Path.home() / "Projects" / "mujoco_menagerie"
STRETCH_XML = Path("hello_robot_stretch_3") / "stretch.xml"
ROBOT_PREFIX = "stretch/"  # Put in front of every name in the robot model, like "stretch/lift".


def find_stretch_xml() -> Path:
    """Return the path to the Stretch 3 model file, or raise if Menagerie can't be found."""

    menagerie = Path(os.environ.get(MENAGERIE_ENV_VAR, DEFAULT_MENAGERIE_PATH))
    stretch_xml = menagerie / STRETCH_XML

    if not stretch_xml.is_file():
        raise FileNotFoundError(f"No Stretch model at {stretch_xml}. Set {MENAGERIE_ENV_VAR} to your Menagerie clone.")

    return stretch_xml


def attach_robot(scene: mujoco.MjSpec, robot_spec: mujoco.MjSpec, start: RobotStart) -> None:
    """Place the robot in the scene at its start position, with its physics settings."""

    copy_physics_options(robot_spec, scene)
    frame = scene.worldbody.add_frame(pos=[start.x, start.y, 0], quat=yaw_to_quat(math.radians(start.rotation)))
    frame.attach_body(robot_spec.body("base_link"), ROBOT_PREFIX, "")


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
