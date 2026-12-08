"""Tests for building the MuJoCo scene of an empty apartment from a layout."""

from pathlib import Path

import mujoco
import pytest

from egghunt.project_folders import PREFAB_FOLDER
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.scene.scene_builder import WALL_GROUP, build_scene

TEST_ROOM = Path(__file__).parent / "data" / "test_room.json"


@pytest.fixture(scope="module")
def model() -> mujoco.MjModel:
    """Build and compile the test room."""

    return build_scene(load_layout(TEST_ROOM), PrefabLibrary([PREFAB_FOLDER])).spec.compile()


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
