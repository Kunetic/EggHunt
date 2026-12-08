"""Sets up scene_toolkit's layout editor and Studio plugin for EggHunt's layouts and tasks."""

from pathlib import Path

import mujoco

from egghunt.project_folders import DATA_FOLDER
from egghunt.robot.stretch_model import attach_robot, find_stretch_xml
from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.editor.editor_files import EditorFolders
from scene_toolkit.editor.layout_studio_plugin import LayoutScenePlugin
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.scene.scene_builder import build_scene
from scene_toolkit.task.task_file import check_task, load_task

EDITOR_FOLDERS = EditorFolders(
    layouts=DATA_FOLDER / "layouts", tasks=DATA_FOLDER / "tasks", preview=DATA_FOLDER / "generated" / "editor"
)


def egghunt_scene_plugin(path: Path) -> LayoutScenePlugin:
    """Show a layout or EggHunt task file: a task scene adds the robot and the task's objects."""

    return LayoutScenePlugin(path, egghunt_catalog(), build_task_view, [find_stretch_xml()])


def build_task_view(task_path: Path) -> mujoco.MjSpec:
    """Build a task's scene to look at: the apartment, the task's objects and the robot.

    Unlike the scene for a hunt, it doesn't need a basket, so a task still being made shows up too.
    """

    task = load_task(task_path)
    layout = load_layout(task.layout_path)
    check_task(task, layout)
    spec = build_scene(layout, egghunt_catalog(), task.objects).spec
    attach_robot(spec, mujoco.MjSpec.from_file(str(find_stretch_xml())), task.robot_start)

    return spec
