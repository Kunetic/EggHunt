"""Fills an environment's volumes, and then its task's, before the scene is built.

The environment's volumes come first, from the environment's seed. The task's volumes come next,
from the task's seed, and keep clear of everything the environment holds, spawned objects included.
A seed can be handed in to use instead of both, to get a new scene from the same files.
What's spawned is added to the layout's and the task's objects, so the rest of the toolkit
treats it like any object from a file.
"""

from dataclasses import dataclass, replace

from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.spawning.spawner import spawn
from scene_toolkit.task.task_file import Task


@dataclass(frozen=True)
class FilledScene:
    """The layout and the task with their volumes' objects added, and how many objects didn't fit, by volume id."""

    layout: Layout
    task: Task | None
    left_out: dict[str, int]


def fill_volumes(layout: Layout, task: Task | None, catalog: PrefabCatalog, seed: int | None = None) -> FilledScene:
    """Return the layout and the task (if any) with the objects their volumes spawn."""

    from_layout = spawn(layout, layout.volumes, layout.objects, catalog, layout.seed if seed is None else seed)
    filled_layout = replace(layout, objects=[*layout.objects, *from_layout.objects])
    if task is None:
        return FilledScene(filled_layout, None, from_layout.left_out)

    present = [*filled_layout.objects, *task.objects]
    from_task = spawn(filled_layout, task.volumes, present, catalog, task.seed if seed is None else seed)
    filled_task = replace(task, objects=[*task.objects, *from_task.objects])

    return FilledScene(filled_layout, filled_task, {**from_layout.left_out, **from_task.left_out})


def describe_left_out(left_out: dict[str, int]) -> str:
    """Describe the objects that didn't fit, like "2 objects didn't fit in volume eggs", or "" when all did."""

    parts = [f"{count} in volume {volume_id}" for volume_id, count in left_out.items()]

    return f"Objects that didn't fit: {', '.join(parts)}" if parts else ""
