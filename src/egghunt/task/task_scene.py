"""Builds the full scene for a task: the apartment from its layout, the task's objects, and the robot.

The layout's furniture and the task's eggs and basket are prefabs from EggHunt's prefab folder.
Volumes in the environment and the task are filled first (see scene_toolkit.spawning), so eggs can be
hidden by chance. EggHunt finds its eggs by their prefab among the environment's objects and the task's,
and its basket among the task's.
"""

from dataclasses import dataclass, field, replace
from pathlib import Path

import mujoco

from egghunt.prefabs.basket import BASKET_PREFAB
from egghunt.project_folders import PREFAB_FOLDER
from egghunt.robot.stretch_model import attach_robot, find_stretch_xml
from egghunt.task.egg_reach import EggTarget, find_egg_targets
from scene_toolkit.environment.environment_folder import load_task_in_environment
from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.prefabs.prefab_loader import PlacedPrefab
from scene_toolkit.scene.scene_builder import build_scene
from scene_toolkit.spawning.filling import fill_volumes
from scene_toolkit.task.task_file import Task, check_task


@dataclass(frozen=True)
class TaskScene:
    """A task's scene, ready to compile, with where its eggs and its basket were placed.

    The task holds the objects its volumes spawned too. left_out counts objects that didn't fit, by volume id.
    """

    spec: mujoco.MjSpec
    task: Task
    eggs: list[EggTarget]
    basket: PlacedPrefab
    left_out: dict[str, int] = field(default_factory=dict)

    def tracked(self) -> dict[str, str]:
        """Return the objects the robot's controller follows, by body name, with their kind."""

        return {egg.egg_id: "egg" for egg in self.eggs} | {self.basket.id: "basket"}


def egghunt_catalog() -> PrefabCatalog:
    """Return a prefab catalog for EggHunt's own prefab folder."""

    return PrefabCatalog(PrefabLibrary([PREFAB_FOLDER]))


def load_task_scene(task_path: Path, seed: int | None = None) -> TaskScene:
    """Read a task file and its environment's layout, fill their volumes, and build the task's scene
    with the Stretch from Menagerie. A seed, when given, is used instead of the files' seeds.
    """

    layout, task = load_task_in_environment(task_path)
    catalog = egghunt_catalog()
    filled = fill_volumes(layout, task, catalog, seed)
    robot_spec = mujoco.MjSpec.from_file(str(find_stretch_xml()))
    scene = build_task_scene(filled.task, filled.layout, robot_spec, catalog)

    return replace(scene, left_out=filled.left_out)


def build_task_scene(task: Task, layout: Layout, robot_spec: mujoco.MjSpec, catalog: PrefabCatalog) -> TaskScene:
    """Build the apartment with the task's objects, and add the robot."""

    check_task(task, layout)
    built = build_scene(layout, catalog, task.objects)
    attach_robot(built.spec, robot_spec, task.robot_start)

    baskets = [item.id for item in task.objects if item.prefab == BASKET_PREFAB]
    if len(baskets) != 1:
        raise ValueError(f"The task needs exactly one basket, not {len(baskets)}")

    eggs = find_egg_targets(built, [*layout.objects, *task.objects])

    return TaskScene(built.spec, task, eggs, built.objects[baskets[0]])
