"""Tests for the mug, a prefab made from a Blender mesh: it loads with its mesh and texture and behaves like a mug."""

import mujoco
import pytest

from egghunt.project_folders import PREFAB_FOLDER
from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.prefabs.prefab_loader import load_prefab, place_prefab
from scene_toolkit.prefabs.prefab_studio_plugin import prefab_source_files

VISUAL_GROUP = 2
COLLISION_GROUP = 3


@pytest.fixture
def mug_on_floor() -> tuple[mujoco.MjModel, mujoco.MjData]:
    """Place the mug just above a floor, and return the compiled model and its data."""

    scene = mujoco.MjSpec()
    scene.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_PLANE, size=[1, 1, 0.1])
    mug = load_prefab(PrefabLibrary([PREFAB_FOLDER]).find("mug"))
    place_prefab(scene, mug, "mug1", (0.3, 0.2, 0.01), 0.0)
    model = scene.compile()

    return model, mujoco.MjData(model)


def test_mug_has_its_mesh_and_texture(mug_on_floor: tuple[mujoco.MjModel, mujoco.MjData]) -> None:
    model, _ = mug_on_floor

    assert model.nmesh == 1 and model.mesh_vertnum[0] > 100
    assert model.ntex == 1
    assert model.geom("mug1/visual").matid >= 0


def test_mug_is_drawn_by_its_mesh_but_touches_with_simple_shapes(mug_on_floor: tuple) -> None:
    model, _ = mug_on_floor
    visual, cup = model.geom("mug1/visual"), model.geom("mug1/cup")

    assert visual.group == VISUAL_GROUP and visual.contype == 0 and visual.conaffinity == 0
    assert cup.group == COLLISION_GROUP and cup.contype == 1
    assert model.body("mug1").mass == pytest.approx(0.3)


def test_mug_settles_upright_on_the_floor(mug_on_floor: tuple[mujoco.MjModel, mujoco.MjData]) -> None:
    model, data = mug_on_floor
    mujoco.mj_step(model, data, nstep=int(2.0 / model.opt.timestep))

    body = data.body("mug1")
    assert body.xpos == pytest.approx((0.3, 0.2, 0.0), abs=0.002)
    assert body.xmat.reshape(3, 3)[2, 2] == pytest.approx(1.0, abs=1e-3)  # Its up still points up.


def test_viewer_watches_the_mugs_mesh_and_texture() -> None:
    names = {file.name for file in prefab_source_files(PREFAB_FOLDER / "mug" / "mug.xml")}

    assert {"mug.xml", "mug.obj", "mug.png"} <= names
