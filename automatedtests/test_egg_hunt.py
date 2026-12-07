"""Tests for the egg hunt: the Stretch fetches the egg from the table and drops it in the basket.

The full run is the real check that the robot, the egg, the basket and the controller work together.
"""

import math
from pathlib import Path

import mujoco
import pytest

from egghunt.robot.control_loop import run_controller
from egghunt.robot.egg_hunt_controller import make_egg_hunt
from egghunt.scene.basket import BASKET_ID, is_inside_basket
from egghunt.scene.egg import EGG_RADIUS
from egghunt.task.task_scene import TaskScene, load_task_scene
from egghunt.world.sim_reader import read_world_state

TEST_TASK = Path(__file__).parent / "data" / "test_task.json"
TABLE_HEIGHT = 0.75  # The test room's table.


@pytest.fixture
def task_scene() -> TaskScene:
    """Build the test task, or skip when Menagerie isn't installed."""

    try:
        return load_task_scene(TEST_TASK)
    except FileNotFoundError as error:
        pytest.skip(str(error))


def test_egg_is_placed_near_the_table_edge(task_scene: TaskScene) -> None:
    # The test table stands at (2, 3.5), 0.8 m deep and not turned, so its near edge is at y = 3.1.
    egg = task_scene.eggs[0]

    assert egg.position[:2] == pytest.approx((2.0, 3.2))
    assert egg.approach == pytest.approx((0.0, 1.0))


def test_egg_settles_on_the_table(task_scene: TaskScene) -> None:
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_step(model, data, nstep=500)

    assert data.body("egg1").xpos[2] == pytest.approx(TABLE_HEIGHT + EGG_RADIUS, abs=0.005)


def test_world_state_shows_robot_start_egg_and_basket(task_scene: TaskScene) -> None:
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    world = read_world_state(model, data, {"egg1": "egg", BASKET_ID: "basket"})
    # The test task's robot starts at (1.5, 1.5), facing along +y; the basket stands at (3.3, 0.8).
    assert (world.robot.x, world.robot.y) == pytest.approx((1.5, 1.5))
    assert world.robot.yaw == pytest.approx(math.pi / 2)
    assert world.find("egg1").position == pytest.approx(task_scene.eggs[0].position)
    assert world.find(BASKET_ID).position[:2] == pytest.approx((3.3, 0.8))


def test_robot_puts_the_egg_in_the_basket(task_scene: TaskScene) -> None:
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs, BASKET_ID)

    run_controller(model, data, hunt, {"egg1": "egg", BASKET_ID: "basket"}, max_seconds=200)
    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    assert hunt.finished

    # Let the egg come to rest, then check it's in the basket.
    mujoco.mj_step(model, data, nstep=500)
    assert is_inside_basket(tuple(data.body("egg1").xpos), task_scene.task.basket)
