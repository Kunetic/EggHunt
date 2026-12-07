"""Tests for building a MuJoCo scene from a layout with the Stretch robot in it."""

from pathlib import Path

import mujoco
import pytest

from egghunt.layout.layout_file import load_layout
from egghunt.robot.stretch_model import find_stretch_xml
from egghunt.scene.scene_builder import build_scene

TEST_ROOM = Path(__file__).parent.parent / "data" / "layouts" / "test_room.json"


@pytest.fixture(scope="module")
def robot_xml() -> Path:
    """Find the Stretch model, or skip these tests when Menagerie isn't installed."""

    try:
        return find_stretch_xml()
    except FileNotFoundError as error:
        pytest.skip(str(error))


@pytest.fixture(scope="module")
def model(robot_xml: Path) -> mujoco.MjModel:
    """Build and compile the test room."""

    scene = build_scene(load_layout(TEST_ROOM), mujoco.MjSpec.from_file(str(robot_xml)))

    return scene.compile()


def test_robot_has_all_its_actuators(model: mujoco.MjModel) -> None:
    names = [model.actuator(index).name for index in range(model.nu)]

    assert len(names) == 8
    assert "stretch/forward" in names
    assert "stretch/grip" in names


def test_scene_keeps_the_robot_physics_settings(model: mujoco.MjModel, robot_xml: Path) -> None:
    robot_model = mujoco.MjModel.from_xml_path(str(robot_xml))

    assert model.opt.integrator == robot_model.opt.integrator
    assert model.opt.cone == robot_model.opt.cone
    assert model.opt.noslip_iterations == robot_model.opt.noslip_iterations


def test_walls_corners_and_table_exist(model: mujoco.MjModel) -> None:
    geom_names = {model.geom(index).name for index in range(model.ngeom)}

    # The door wall is cut into three pieces, the window wall into four.
    assert {"w1_0", "w1_1", "w1_2"} <= geom_names
    assert {"w2_0", "w2_1", "w2_2", "w2_3"} <= geom_names
    assert {"post_n1", "table1_top", "table1_leg_3"} <= geom_names


def test_robot_stays_upright_after_a_second(model: mujoco.MjModel) -> None:
    data = mujoco.MjData(model)
    mujoco.mj_step(model, data, nstep=int(1.0 / model.opt.timestep))

    base_height = data.body("stretch/base_link").xpos[2]
    assert -0.05 < base_height < 0.2
