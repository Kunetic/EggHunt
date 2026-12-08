"""Sets up scene_toolkit's layout Studio plugin for EggHunt's layouts and tasks."""

from pathlib import Path

import mujoco

from egghunt.robot.stretch_model import find_stretch_xml
from egghunt.task.task_scene import egghunt_catalog, load_task_scene
from scene_toolkit.editor.layout_studio_plugin import LayoutScenePlugin


def egghunt_scene_plugin(path: Path) -> LayoutScenePlugin:
    """Show a layout or EggHunt task file: a task scene adds the robot, the basket and the eggs."""

    def build_task_spec(task_path: Path) -> mujoco.MjSpec:
        return load_task_scene(task_path).spec

    return LayoutScenePlugin(path, egghunt_catalog(), build_task_spec, [find_stretch_xml()])
