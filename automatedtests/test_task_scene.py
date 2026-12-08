"""Tests for building a task's scene: the apartment plus the robot, the basket and the eggs."""

import shutil
from dataclasses import replace
from pathlib import Path

import mujoco
import pytest

from egghunt.robot.stretch_model import find_stretch_xml
from egghunt.task.task_scene import TaskScene, load_task_scene
from scene_toolkit.layout.layout_file import load_layout, save_layout
from scene_toolkit.layout.placed_objects import ObjectAnchor
from scene_toolkit.layout.volumes import Volume
from scene_toolkit.task.task_file import load_task, save_task

TEST_TASK = Path(__file__).parent / "data" / "test_room" / "tasks" / "test_task.json"
DRAWER_TASK = Path(__file__).parent / "data" / "drawer_room" / "tasks" / "drawer_task.json"


@pytest.fixture(scope="module")
def task_scene() -> TaskScene:
    """Build the test task, or skip these tests when Menagerie isn't installed."""

    try:
        return load_task_scene(TEST_TASK)
    except FileNotFoundError as error:
        pytest.skip(str(error))


@pytest.fixture(scope="module")
def model(task_scene: TaskScene) -> mujoco.MjModel:
    return task_scene.spec.compile()


def test_robot_has_all_its_actuators(model: mujoco.MjModel) -> None:
    names = [model.actuator(index).name for index in range(model.nu)]

    assert len(names) == 10
    assert "stretch/left_wheel_vel" in names
    assert "stretch/gripper" in names


def test_scene_keeps_the_robot_physics_settings(model: mujoco.MjModel) -> None:
    robot_model = mujoco.MjModel.from_xml_path(str(find_stretch_xml()))

    assert model.opt.integrator == robot_model.opt.integrator
    assert model.opt.cone == robot_model.opt.cone
    assert model.opt.noslip_iterations == robot_model.opt.noslip_iterations


def test_robot_stands_at_its_start_and_stays_upright(model: mujoco.MjModel) -> None:
    data = mujoco.MjData(model)
    mujoco.mj_step(model, data, nstep=int(1.0 / model.opt.timestep))

    base = data.body("stretch/base_link").xpos
    assert base[:2] == pytest.approx((1.5, 1.5), abs=0.1)
    assert -0.05 < base[2] < 0.2


def test_basket_and_egg_are_placed(task_scene: TaskScene, model: mujoco.MjModel) -> None:
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    assert data.body(task_scene.basket.id).xpos[:2] == pytest.approx((3.3, 0.8))
    assert [egg.egg_id for egg in task_scene.eggs] == ["egg1"]
    assert data.body("egg1").xpos == pytest.approx(task_scene.eggs[0].position)


def test_eggs_from_a_volume_on_the_table_become_targets(tmp_path: Path) -> None:
    room = tmp_path / "test_room"
    shutil.copytree(TEST_TASK.parent.parent, room)
    task = load_task(room / "tasks" / "test_task.json")
    hidden = Volume("hidden", ObjectAnchor("table1", 0.0, 0.0, 0, "top"), None, {"egg": 1}, (2, 2))
    save_task(replace(task, volumes=[hidden]), room / "tasks" / "test_task.json")

    try:
        scene = load_task_scene(room / "tasks" / "test_task.json", seed=4)
    except FileNotFoundError as error:
        pytest.skip(str(error))

    assert [egg.egg_id for egg in scene.eggs] == ["egg1", "hidden_1", "hidden_2"]
    assert not scene.left_out
    assert load_task_scene(room / "tasks" / "test_task.json", seed=4).task == scene.task


def test_eggs_in_the_environment_are_hunted_too_and_know_their_drawer(tmp_path: Path) -> None:
    room = tmp_path / "drawer_room"
    shutil.copytree(DRAWER_TASK.parent.parent, room)
    layout = load_layout(room / "environment.json")
    in_drawer = Volume("in_drawer", ObjectAnchor("cabinet1", 0.0, 0.0, 0, "drawer_3"), None, {"egg": 1}, (1, 1))
    save_layout(replace(layout, volumes=[in_drawer]), room / "environment.json")

    try:
        scene = load_task_scene(room / "tasks" / "drawer_task.json")
    except FileNotFoundError as error:
        pytest.skip(str(error))

    drawers = {egg.egg_id: egg.drawer for egg in scene.eggs}
    assert drawers == {"in_drawer_1": "cabinet1/drawer_3", "egg1": "cabinet1/drawer_2"}
