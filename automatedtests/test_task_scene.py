"""Tests for building a task's scene: the apartment plus the robot, the basket and the eggs."""

from pathlib import Path

import mujoco
import pytest

from egghunt.prefabs.basket import BASKET_ID
from egghunt.robot.stretch_model import find_stretch_xml
from egghunt.task.task_scene import TaskScene, load_task_scene

TEST_TASK = Path(__file__).parent / "data" / "test_task.json"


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

    assert data.body(BASKET_ID).xpos[:2] == pytest.approx((3.3, 0.8))
    assert [egg.egg_id for egg in task_scene.eggs] == ["egg1"]
    assert data.body("egg1").xpos == pytest.approx(task_scene.eggs[0].position)
