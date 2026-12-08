"""Shows a layout or task file as a live 3D scene in MuJoCo Studio.

This is a Studio plugin. When Studio asks for a model, it builds one from the file:
a layout file gives the apartment with its objects. A task file gives whatever the project
builds for its tasks, like a robot hunting eggs, so the project hands in a function for that.
It asks Studio to watch every file the scene is made from, so saving one rebuilds the 3D scene.
The layout editor points it at its preview file, which it rewrites after every edit.
The watched files are asked for again on every rebuild, so switching between a layout and a task works.
"""

from collections.abc import Callable
from pathlib import Path

import mujoco
from mujoco.studio import messages, plugin

from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.scene.scene_builder import build_scene
from scene_toolkit.task.task_file import is_task_file, load_task


class LayoutScenePlugin(plugin.SimPlugin):
    """Builds the Studio scene from a layout or task file and rebuilds it when a file changes."""

    def __init__(
        self,
        path: Path,
        catalog: PrefabCatalog,
        build_task_spec: Callable[[Path], mujoco.MjSpec],
        task_extra_files: list[Path],
    ) -> None:
        """Show a layout or task file.

        build_task_spec builds a task file's scene; task_extra_files are more files a task scene
        is made from, like a robot model, so changes to them rebuild the scene too.
        """

        self.path = path
        self.catalog = catalog
        self.build_task_spec = build_task_spec
        self.task_extra_files = task_extra_files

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
            return self.build_task_spec(self.path)

        return build_scene(load_layout(self.path), self.catalog).spec

    def source_files(self) -> list[Path]:
        """Return the files the scene is built from."""

        if is_task_file(self.path):
            return [self.path, load_task(self.path).layout_path, *self.task_extra_files]

        return [self.path]
