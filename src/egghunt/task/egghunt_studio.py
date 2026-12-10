"""Sets up scene_toolkit's layout editor and Studio plugin for EggHunt's layouts and tasks."""

import sys
from pathlib import Path

import mujoco

from egghunt.project_folders import DATA_FOLDER, ENVIRONMENT_FOLDER, PROJECT_FOLDER, VISUAL_SETTINGS_FILE
from egghunt.robot.stretch_model import attach_robot, find_stretch_xml
from egghunt.task.task_scene import egghunt_catalog, egghunt_visuals
from scene_toolkit.editor.editor_files import EditorFolders
from scene_toolkit.editor.layout_studio_plugin import LayoutScenePlugin
from scene_toolkit.environment.environment_folder import load_task_in_environment
from scene_toolkit.scene.scene_builder import build_scene
from scene_toolkit.spawning.filling import fill_volumes

EDITOR_FOLDERS = EditorFolders(environments=ENVIRONMENT_FOLDER, preview=DATA_FOLDER / "generated" / "editor")
RUN_FOLDER = DATA_FOLDER / "generated" / "editor_run"  # Where the editor puts the task it runs.
HUNT_SCRIPT = PROJECT_FOLDER / "scripts" / "run_egg_hunt.py"


def hunt_command(task_path: Path) -> list[str]:
    """Return the command line that runs an egg hunt on a task in MuJoCo's viewer.

    Python's output is unbuffered, so the editor sees each line the hunt prints as it happens.
    """

    return [sys.executable, "-u", str(HUNT_SCRIPT), str(task_path)]


def egghunt_scene_plugin(path: Path) -> LayoutScenePlugin:
    """Show an environment, or one of its tasks with the robot and the task's objects."""

    return LayoutScenePlugin(path, egghunt_catalog(), build_task_view, [find_stretch_xml()], VISUAL_SETTINGS_FILE)


def build_task_view(task_path: Path) -> mujoco.MjSpec:
    """Build a task's scene to look at: the apartment, the task's objects and the robot.

    Unlike the scene for a hunt, it skips checking the task, so a task still being made shows up too.
    """

    layout, task = load_task_in_environment(task_path)
    catalog = egghunt_catalog()
    filled = fill_volumes(layout, task, catalog)
    spec = build_scene(filled.layout, catalog, filled.task.objects, egghunt_visuals(layout.seed)).spec
    attach_robot(spec, mujoco.MjSpec.from_file(str(find_stretch_xml())), task.robot_start)

    return spec
