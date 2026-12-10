"""Tests for showing EggHunt tasks in Studio."""

import shutil
from pathlib import Path

import mujoco

from egghunt.task.egghunt_studio import build_task_view, egghunt_scene_plugin
from scene_toolkit.task.task_file import RobotStart, Task, save_task

DATA = Path(__file__).parent / "data"


def test_an_empty_task_still_shows(tmp_path: Path) -> None:
    shutil.copytree(DATA / "test_room", tmp_path / "room")
    path = tmp_path / "room" / "tasks" / "bare.json"
    save_task(Task(RobotStart(1.5, 1.5, 0.0), []), path)

    model = build_task_view(path).compile()

    assert mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "table1") >= 0


def test_the_scene_plugin_can_be_pointed_at_another_environment() -> None:
    plugin = egghunt_scene_plugin(DATA / "test_room")

    plugin.point_at(DATA / "drawer_room" / "environment.json")

    assert plugin.environment_path == (DATA / "drawer_room" / "environment.json").resolve()
    assert plugin.task_path is None
