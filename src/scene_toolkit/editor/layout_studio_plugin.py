"""Shows an environment, or one of its tasks, as a live 3D scene in MuJoCo Studio.

This is a Studio plugin. When Studio asks for a model, it builds one from the files:
an environment gives the apartment with its furniture. A task gives whatever the project
builds for its tasks, like a robot hunting eggs, so the project hands in a function for that.
It asks Studio to watch every file the scene is made from, so saving one rebuilds the 3D scene.

The layout editor points it at the task in its preview environment. When that task file
doesn't exist, the environment is shown on its own. The watched files are asked for again
on every rebuild, so a task file that appears or disappears is noticed as soon as the
environment file is written after it (the editor always writes it last).
A visual settings file, when handed in, gives the scene its sky and sunlight, drawn from the layout's seed;
it's watched too, so its ranges can be tuned while looking at the scene.
"""

from collections.abc import Callable
from pathlib import Path

import mujoco
from mujoco.studio import messages, plugin

from scene_toolkit.environment.environment_folder import environment_file
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.scene.scene_builder import build_scene
from scene_toolkit.scene.visual_settings import draw_visuals, load_visual_settings
from scene_toolkit.spawning.filling import fill_volumes


class LayoutScenePlugin(plugin.SimPlugin):
    """Builds the Studio scene from an environment or a task and rebuilds it when a file changes."""

    def __init__(
        self,
        path: Path,
        catalog: PrefabCatalog,
        build_task_spec: Callable[[Path], mujoco.MjSpec],
        task_extra_files: list[Path],
        visual_settings_file: Path | None = None,
    ) -> None:
        """Show an environment (its folder or its environment.json) or a task file in its tasks/ folder.

        build_task_spec builds a task's scene; task_extra_files are more files a task scene
        is made from, like a robot model, so changes to them rebuild the scene too.
        visual_settings_file gives the scene's sky and sunlight; without it, the scene gets the default daylight.
        """

        self.catalog = catalog
        self.build_task_spec = build_task_spec
        self.task_extra_files = task_extra_files
        self.visual_settings_file = visual_settings_file
        self.point_at(path)

    def point_at(self, path: Path) -> None:
        """Take an environment or a task as the thing to show; the scene is built when Studio asks for it."""

        self.path = path.resolve()
        self.task_path = self.path if self.path.parent.name == "tasks" else None
        folder = self.path.parent.parent if self.task_path else (self.path if self.path.is_dir() else self.path.parent)
        self.environment_path = environment_file(folder)

    def show(self, path: Path) -> None:
        """Show another environment or task from now on, and send its scene to Studio at once."""

        self.point_at(path)
        self.on_load_model(messages.LoadModelEvent(path=""))

    @messages.handler
    def on_load_model(self, event: messages.LoadModelEvent) -> bool:
        """Build the scene and hand it to Studio."""

        # A file dropped onto the viewer is loaded by Studio itself.
        if event.path:
            return False

        # A broken file shows an empty scene instead of crashing,
        # and the files stay watched so saving a fix brings the scene back.
        watched_files = [self.environment_path]
        try:
            watched_files = self.source_files()
            model = self.build_spec().compile()
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Could not build scene from {self.path}: {error}")
            model = mujoco.MjSpec().compile()

        self.handle.set_model(model, watch=watched_files)

        return True

    def showing_task(self) -> bool:
        """Tell whether a task is shown, rather than the environment on its own."""

        return self.task_path is not None and self.task_path.is_file()

    def build_spec(self) -> mujoco.MjSpec:
        """Build the scene from the files."""

        if self.showing_task():
            return self.build_task_spec(self.task_path)

        layout = load_layout(self.environment_path)
        filled = fill_volumes(layout, None, self.catalog)
        visuals = None
        if self.visual_settings_file:
            visuals = draw_visuals(load_visual_settings(self.visual_settings_file), layout.seed)

        return build_scene(filled.layout, self.catalog, visuals=visuals).spec

    def source_files(self) -> list[Path]:
        """Return the files the scene is built from."""

        settings = [self.visual_settings_file] if self.visual_settings_file else []
        if self.showing_task():
            return [self.environment_path, self.task_path, *self.task_extra_files, *settings]

        return [self.environment_path, *settings]
