"""Builds the full scene for a task: the apartment from its layout, plus the robot, the basket and the eggs.

The furniture, the basket and the eggs are prefabs from EggHunt's prefab folder.
"""

import math
from dataclasses import dataclass
from pathlib import Path

import mujoco

from egghunt.prefabs.basket import BASKET_ID
from egghunt.project_folders import PREFAB_FOLDER
from egghunt.robot.stretch_model import attach_robot, find_stretch_xml
from egghunt.task.table_egg import TableEgg, place_egg_on_table
from egghunt.task.task_file import Task, load_task
from scene_toolkit.layout.layout_file import Layout, load_layout
from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.prefabs.prefab_loader import load_prefab, place_prefab
from scene_toolkit.scene.scene_builder import build_scene


@dataclass(frozen=True)
class TaskScene:
    """A task's scene, ready to compile, with where its eggs were placed."""

    spec: mujoco.MjSpec
    task: Task
    eggs: list[TableEgg]


def load_task_scene(task_path: Path) -> TaskScene:
    """Read a task file and its layout, and build the task's scene with the Stretch from Menagerie."""

    task = load_task(task_path)
    robot_spec = mujoco.MjSpec.from_file(str(find_stretch_xml()))

    library = PrefabLibrary([PREFAB_FOLDER])

    return build_task_scene(task, load_layout(task.layout_path), robot_spec, library)


def build_task_scene(task: Task, layout: Layout, robot_spec: mujoco.MjSpec, library: PrefabLibrary) -> TaskScene:
    """Build the apartment and add the task's robot, basket and eggs."""

    built = build_scene(layout, library)
    spec = built.spec
    attach_robot(spec, robot_spec, task.robot_start)
    basket_spot, basket_yaw = (task.basket.x, task.basket.y, 0.0), math.radians(task.basket.rotation)
    place_prefab(spec, load_prefab(library.find("basket")), BASKET_ID, basket_spot, basket_yaw)

    # Each egg goes on its own table, near the table's edge.
    if len({egg.table for egg in task.eggs}) < len(task.eggs):
        raise ValueError("Each egg needs a table of its own for now")
    eggs = []
    for egg in task.eggs:
        if egg.table not in built.furniture:
            raise ValueError(f"Egg {egg.id} is on table {egg.table}, but the layout has no such table")
        eggs.append(place_egg_on_table(spec, library, egg.id, built.furniture[egg.table]))

    return TaskScene(spec, task, eggs)
