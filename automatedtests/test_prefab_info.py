"""Tests for describing prefabs: footprints, heights, slots, and whether they move freely."""

import mujoco
import numpy as np
import pytest

from egghunt.project_folders import PREFAB_FOLDER
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.prefabs.prefab_library import PrefabLibrary


@pytest.fixture(scope="module")
def catalog() -> PrefabCatalog:
    return PrefabCatalog(PrefabLibrary([PREFAB_FOLDER]))


def test_catalog_lists_the_projects_prefabs(catalog: PrefabCatalog) -> None:
    assert {"basket", "cabinet", "egg", "mug", "table"} <= set(catalog.names())


def test_table_footprint_and_height_follow_its_size(catalog: PrefabCatalog) -> None:
    table = catalog.describe("table", {"size": [1.0, 0.6, 0.7]})

    assert table.footprint == pytest.approx((-0.5, 0.5, -0.3, 0.3))
    assert table.height == pytest.approx(0.7)
    assert set(table.slots) == {"top"} and not table.movable


def test_cabinet_footprint_includes_its_handles(catalog: PrefabCatalog) -> None:
    cabinet = catalog.describe("cabinet")

    assert cabinet.footprint[3] == pytest.approx(0.225)  # The back, at half the depth.
    assert cabinet.footprint[2] < -0.225 - 0.02  # The handles stick out at the front.


def test_mug_footprint_comes_from_its_touching_shapes(catalog: PrefabCatalog) -> None:
    mug = catalog.describe("mug")

    assert mug.movable
    assert mug.footprint == pytest.approx((-0.04, 0.068, -0.04, 0.04))


def test_every_prefab_stands_on_its_origin(catalog: PrefabCatalog) -> None:
    for name in catalog.names():
        model = catalog.load(name).compile()
        assert catalog.describe(name).height > 0, name
        # Nothing hangs below the origin by more than a rounding error.
        assert min_geom_bottom(model) == pytest.approx(0.0, abs=1e-6), name


def test_descriptions_are_remembered(catalog: PrefabCatalog) -> None:
    assert catalog.describe("table") is catalog.describe("table")
    assert catalog.describe("table") is not catalog.describe("table", {"size": [2.0, 1.0, 0.7]})


def min_geom_bottom(model: mujoco.MjModel) -> float:
    """Return the lowest point of the touching parts, with the prefab at its starting pose."""

    data = mujoco.MjData(model)
    mujoco.mj_kinematics(model, data)
    lowest = np.inf
    for geom in range(model.ngeom):
        if model.geom_contype[geom] == 0 and model.geom_conaffinity[geom] == 0:
            continue
        center, half = model.geom_aabb[geom, :3], model.geom_aabb[geom, 3:]
        rotation = data.geom_xmat[geom].reshape(3, 3)
        corners = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * half + center
        lowest = min(lowest, float((corners @ rotation.T + data.geom_xpos[geom])[:, 2].min()))

    return lowest
