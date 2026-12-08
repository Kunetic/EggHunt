"""Builds the full scene for a task: the apartment from its layout, plus the robot, the basket and the eggs."""

from dataclasses import dataclass
from pathlib import Path

import mujoco

from egghunt.robot.stretch_model import attach_robot, find_stretch_xml
from egghunt.scene.basket import add_basket
from egghunt.task.table_egg import TableEgg, place_egg_on_table
from egghunt.task.task_file import Task, load_task
from scene_toolkit.layout.layout_file import Layout, load_layout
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

    return build_task_scene(task, load_layout(task.layout_path), robot_spec)


def build_task_scene(task: Task, layout: Layout, robot_spec: mujoco.MjSpec) -> TaskScene:
    """Build the apartment and add the task's robot, basket and eggs."""

    spec = build_scene(layout)
    attach_robot(spec, robot_spec, task.robot_start)
    add_basket(spec, task.basket)

    # Each egg goes on its own table, near the table's edge.
    tables = {piece.id: piece for piece in layout.furniture if piece.type == "table"}
    if len({egg.table for egg in task.eggs}) < len(task.eggs):
        raise ValueError("Each egg needs a table of its own for now")
    eggs = []
    for egg in task.eggs:
        if egg.table not in tables:
            raise ValueError(f"Egg {egg.id} is on table {egg.table}, but the layout has no such table")
        eggs.append(place_egg_on_table(spec, egg.id, tables[egg.table]))

    return TaskScene(spec, task, eggs)
