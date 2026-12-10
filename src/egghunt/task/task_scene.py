"""Builds the full scene for a task: the apartment from its layout, the task's objects, and the robot.

The layout's furniture and the task's eggs are prefabs from EggHunt's prefab folder.
Volumes in the environment and the task are filled first (see scene_toolkit.spawning), so eggs can be
hidden by chance. EggHunt finds its eggs by their prefab among the environment's objects and the task's.
The robot collects them in its own basket, so the task needs none.
The sky and sunlight are drawn from EggHunt's visual settings, with the same seed as the volumes.
"""

from dataclasses import dataclass, field, replace
from pathlib import Path

import mujoco

from egghunt.project_folders import MATERIAL_FOLDER, PREFAB_FOLDER, VISUAL_SETTINGS_FILE
from egghunt.robot.stretch_model import attach_robot, find_stretch_xml
from egghunt.task.egg_reach import EggTarget, find_egg_targets
from scene_toolkit.environment.environment_folder import load_task_in_environment
from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.scene.materials import MaterialLibrary
from scene_toolkit.scene.scene_builder import build_scene
from scene_toolkit.scene.visual_settings import SceneVisuals, draw_visuals, load_visual_settings
from scene_toolkit.spawning.filling import fill_volumes
from scene_toolkit.task.task_file import Task, check_task


@dataclass(frozen=True)
class TaskScene:
    """A task's scene, ready to compile, with where its eggs were placed.

    The task holds the objects its volumes spawned too. left_out counts objects that didn't fit, by volume id.
    """

    spec: mujoco.MjSpec
    task: Task
    eggs: list[EggTarget]
    left_out: dict[str, int] = field(default_factory=dict)

    def tracked(self) -> dict[str, str]:
        """Return the objects the robot's controller follows, by body name, with their kind."""

        return {egg.egg_id: "egg" for egg in self.eggs}


def egghunt_catalog() -> PrefabCatalog:
    """Return a prefab catalog for EggHunt's own prefab and material folders."""

    return PrefabCatalog(PrefabLibrary([PREFAB_FOLDER]), MaterialLibrary([MATERIAL_FOLDER]))


def egghunt_visuals(seed: int) -> SceneVisuals:
    """Draw a scene's sky and sunlight from EggHunt's visual settings file."""

    return draw_visuals(load_visual_settings(VISUAL_SETTINGS_FILE), seed)


def load_task_scene(task_path: Path, seed: int | None = None) -> TaskScene:
    """Read a task file and its environment's layout, fill their volumes, and build the task's scene
    with the Stretch from Menagerie. A seed, when given, is used instead of the files' seeds.
    """

    layout, task = load_task_in_environment(task_path)
    catalog = egghunt_catalog()
    filled = fill_volumes(layout, task, catalog, seed)
    robot_spec = mujoco.MjSpec.from_file(str(find_stretch_xml()))
    visuals = egghunt_visuals(layout.seed if seed is None else seed)
    scene = build_task_scene(filled.task, filled.layout, robot_spec, catalog, visuals)

    return replace(scene, left_out=filled.left_out)


def build_task_scene(
    task: Task,
    layout: Layout,
    robot_spec: mujoco.MjSpec,
    catalog: PrefabCatalog,
    visuals: SceneVisuals | None = None,
) -> TaskScene:
    """Build the apartment with the task's objects, and add the robot. Without visuals, it gets the default daylight."""

    check_task(task, layout)
    built = build_scene(layout, catalog, task.objects, visuals)
    attach_robot(built.spec, robot_spec, task.robot_start)

    eggs = find_egg_targets(built, [*layout.objects, *task.objects])

    return TaskScene(built.spec, task, eggs)
