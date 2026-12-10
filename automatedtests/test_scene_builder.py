"""Tests for building the MuJoCo scene of an empty apartment from a layout."""

from pathlib import Path

import mujoco
import numpy as np
import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.scene.scene_builder import CEILING_GROUP, WALL_GROUP, build_scene

TEST_ROOM = Path(__file__).parent / "data" / "test_room" / "environment.json"


@pytest.fixture(scope="module")
def model() -> mujoco.MjModel:
    """Build and compile the test room."""

    return build_scene(load_layout(TEST_ROOM), egghunt_catalog()).spec.compile()


def test_walls_corners_and_table_exist(model: mujoco.MjModel) -> None:
    geom_names = {model.geom(index).name for index in range(model.ngeom)}

    # The door wall is cut into three pieces, the window wall into four.
    assert {"w1_0", "w1_1", "w1_2"} <= geom_names
    assert {"w2_0", "w2_1", "w2_2", "w2_3"} <= geom_names
    assert {"post_n1", "table1/top", "table1/leg_3"} <= geom_names


def test_walls_can_be_hidden_but_furniture_stays(model: mujoco.MjModel) -> None:
    assert model.geom("w1_0").group == WALL_GROUP
    assert model.geom("post_n1").group == WALL_GROUP
    assert model.geom("table1/top").group == 0


def test_ceiling_is_hidden_and_never_collides(model: mujoco.MjModel) -> None:
    ceiling = model.geom("ceiling")

    assert ceiling.group == CEILING_GROUP
    assert ceiling.contype == 0
    assert ceiling.conaffinity == 0


def test_daylight_has_a_sky_a_sun_and_a_fill_light(model: mujoco.MjModel) -> None:
    assert model.light("sky_light").type == mujoco.mjtLightType.mjLIGHT_IMAGE
    assert model.light("sun").castshadow
    assert not model.light("fill").castshadow
    # The fill light shines exactly against the sun.
    np.testing.assert_allclose(model.light("fill").dir, -model.light("sun").dir)


def test_filament_draws_without_ambient_occlusion(model: mujoco.MjModel) -> None:
    assert model.numeric("filament.ao.enabled").data[0] == 0


def test_windows_get_a_closed_frame_in_the_wall_group(model: mujoco.MjModel) -> None:
    window = model.body("window1").id
    parts = {model.geom(index).name for index in range(model.ngeom) if model.geom_bodyid[index] == window}

    assert {"window1/lining_bottom", "window1/casing_0_bottom", "window1/casing_1_head"} <= parts
    assert all(model.geom(name).group == WALL_GROUP for name in parts)


def test_a_see_through_ceiling_always_keeps_the_sun_out(model: mujoco.MjModel) -> None:
    shade = model.geom("ceiling_shade")

    assert shade.group == 0
    assert shade.rgba[3] == 0
    assert shade.contype == 0
    assert shade.conaffinity == 0
