"""Shows a layout or task file as a live 3D scene in MuJoCo Studio.

This is a Studio plugin. When Studio asks for a model, it builds one from the file:
a layout file gives the empty apartment, a task file gives its apartment with the
robot, the basket and the eggs. It asks Studio to watch every file the scene is made from,
so saving one (by hand or from the layout editor) rebuilds the 3D scene.
"""

from pathlib import Path

import mujoco
from mujoco.studio import messages, plugin

from egghunt.project_folders import PREFAB_FOLDER
from egghunt.robot.stretch_model import find_stretch_xml
from egghunt.task.task_file import is_task_file, load_task
from egghunt.task.task_scene import load_task_scene
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.scene.scene_builder import build_scene


class LayoutScenePlugin(plugin.SimPlugin):
    """Builds the Studio scene from a layout or task file and rebuilds it when a file changes."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @messages.handler
    def on_load_model(self, event: messages.LoadModelEvent) -> bool:
        """Build the scene and hand it to Studio."""

        # A file dropped onto the viewer is loaded by Studio itself.
        if event.path:
            return False

        # A broken file shows an empty scene instead of crashing,
        # and the files stay watched so saving a fix brings the scene back.
        watched_files = [self.path]
        try:
            watched_files = self.source_files()
            model = self.build_spec().compile()
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Could not build scene from {self.path}: {error}")
            model = mujoco.MjSpec().compile()

        self.handle.set_model(model, watch=watched_files)

        return True

    def build_spec(self) -> mujoco.MjSpec:
        """Build the scene from the file."""

        if is_task_file(self.path):
            return load_task_scene(self.path).spec

        return build_scene(load_layout(self.path), PrefabLibrary([PREFAB_FOLDER])).spec

    def source_files(self) -> list[Path]:
        """Return the files the scene is built from."""

        if is_task_file(self.path):
            return [self.path, load_task(self.path).layout_path, find_stretch_xml()]

        return [self.path]
