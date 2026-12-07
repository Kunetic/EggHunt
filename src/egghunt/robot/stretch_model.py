"""Finds the Stretch 3 robot model.

The robot comes unchanged from MuJoCo Menagerie, Google DeepMind's collection of robot models.
Menagerie is cloned outside this project. Set MENAGERIE_PATH to point at the clone;
without it we look in ~/Projects/mujoco_menagerie.
"""

import os
from pathlib import Path

MENAGERIE_ENV_VAR = "MENAGERIE_PATH"
DEFAULT_MENAGERIE_PATH = Path.home() / "Projects" / "mujoco_menagerie"
STRETCH_XML = Path("hello_robot_stretch_3") / "stretch.xml"


def find_stretch_xml() -> Path:
    """Return the path to the Stretch 3 model file, or raise if Menagerie can't be found."""

    menagerie = Path(os.environ.get(MENAGERIE_ENV_VAR, DEFAULT_MENAGERIE_PATH))
    stretch_xml = menagerie / STRETCH_XML

    if not stretch_xml.is_file():
        raise FileNotFoundError(f"No Stretch model at {stretch_xml}. Set {MENAGERIE_ENV_VAR} to your Menagerie clone.")

    return stretch_xml
