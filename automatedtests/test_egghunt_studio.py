"""Tests for showing EggHunt tasks in Studio."""

from pathlib import Path

import mujoco

from egghunt.task.egghunt_studio import build_task_view
from scene_toolkit.task.task_file import RobotStart, Task, save_task

DATA = Path(__file__).parent / "data"


def test_a_task_without_a_basket_still_shows(tmp_path: Path) -> None:
    path = tmp_path / "bare.json"
    save_task(Task((DATA / "test_room.json").resolve(), RobotStart(1.5, 1.5, 0.0), []), path)

    model = build_task_view(path).compile()

    assert mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "table1") >= 0
