"""Tests for the first task: the Stretch picks up one egg from a table.

The full run is the real check that the robot, the egg and the controller work together.
"""

import math
from pathlib import Path

import mujoco
import pytest

from egghunt.layout.layout_file import load_layout
from egghunt.robot.control_loop import apply_targets, run_controller
from egghunt.robot.grasp_controller import GraspController
from egghunt.robot.stretch_model import find_stretch_xml
from egghunt.scene.egg import EGG_RADIUS
from egghunt.scene.scene_builder import build_scene
from egghunt.task.table_egg import TableEgg, place_egg_on_table
from egghunt.world.sim_reader import read_world_state

TEST_ROOM = Path(__file__).parent / "data" / "test_room.json"
TABLE_HEIGHT = 0.75  # The test room's table.


@pytest.fixture
def scene_and_task() -> tuple[mujoco.MjModel, mujoco.MjData, TableEgg]:
    """Build the test room with an egg on its table, or skip when Menagerie isn't installed."""

    try:
        robot_xml = find_stretch_xml()
    except FileNotFoundError as error:
        pytest.skip(str(error))

    layout = load_layout(TEST_ROOM)
    scene = build_scene(layout, mujoco.MjSpec.from_file(str(robot_xml)))
    task = place_egg_on_table(scene, layout.furniture[0])
    model = scene.compile()

    return model, mujoco.MjData(model), task


def test_egg_is_placed_near_the_table_edge(scene_and_task) -> None:
    # The test table stands at (2, 3.5), 0.8 m deep and not turned, so its near edge is at y = 3.1.
    _, _, task = scene_and_task

    assert task.position[:2] == pytest.approx((2.0, 3.2))
    assert task.approach == pytest.approx((0.0, 1.0))


def test_egg_settles_on_the_table(scene_and_task) -> None:
    model, data, task = scene_and_task
    mujoco.mj_step(model, data, nstep=500)

    egg_height = data.body(task.egg_id).xpos[2]
    assert egg_height == pytest.approx(TABLE_HEIGHT + EGG_RADIUS, abs=0.005)


def test_world_state_shows_robot_start_and_egg(scene_and_task) -> None:
    model, data, task = scene_and_task
    mujoco.mj_forward(model, data)

    world = read_world_state(model, data, {task.egg_id: "egg"})
    # The test room's robot starts at (1.5, 1.5), facing along +y.
    assert (world.robot.x, world.robot.y) == pytest.approx((1.5, 1.5))
    assert world.robot.yaw == pytest.approx(math.pi / 2)
    assert world.find(task.egg_id).position == pytest.approx(task.position)


def test_robot_picks_up_the_egg_and_holds_it(scene_and_task) -> None:
    model, data, task = scene_and_task
    controller = GraspController(task.egg_id, task.approach)

    world = run_controller(model, data, controller, {task.egg_id: "egg"}, max_seconds=60)
    assert controller.step == "done", f"Stopped at step {controller.step}"

    # Keep holding for two more seconds: the egg must stay well above the table.
    apply_targets(data, controller.update(world))
    mujoco.mj_step(model, data, nstep=1000)
    assert data.body(task.egg_id).xpos[2] > TABLE_HEIGHT + 0.1
