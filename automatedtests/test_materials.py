"""Tests for the material library, and sharing its materials between placed prefabs."""

import mujoco

from egghunt.project_folders import MATERIAL_FOLDER
from scene_toolkit.scene.materials import MaterialLibrary, share_materials
from scene_toolkit.scene.visual_settings import pick_material

LIBRARY = MaterialLibrary([MATERIAL_FOLDER])


def test_a_material_and_its_texture_are_added_once() -> None:
    scene = mujoco.MjSpec()
    LIBRARY.add_to(scene, "oak_planks")
    LIBRARY.add_to(scene, "oak_planks")
    LIBRARY.add_to(scene, "paint_sage")
    model = scene.compile()

    assert model.nmat == 2
    assert model.ntex == 1
    assert model.material("oak_planks").texuniform


def test_placed_prefabs_share_the_scene_copy_of_a_material() -> None:
    scene = mujoco.MjSpec()
    for number in range(3):
        prefab = mujoco.MjSpec()
        prefab.add_material(name="oak", rgba=[1, 0, 0, 1])
        body = prefab.worldbody.add_body(name="table")
        body.add_geom(type=mujoco.mjtGeom.mjGEOM_BOX, size=[0.1, 0.1, 0.1], material="oak")
        scene.worldbody.add_frame().attach_body(body, f"table{number}/", "")
    share_materials(scene, LIBRARY)
    model = scene.compile()

    assert [model.material(index).name for index in range(model.nmat)] == ["oak"]
    assert set(model.geom_matid) == {0}


def test_every_material_loads() -> None:
    scene = mujoco.MjSpec()
    for name in LIBRARY.names():
        LIBRARY.add_to(scene, name)

    assert scene.compile().nmat == len(LIBRARY.names())


def test_picks_depend_on_the_seed_and_key_only() -> None:
    choices = ["a", "b", "c", "d", "e"]

    assert pick_material(choices, 8, "room1") == pick_material(choices, 8, "room1")
    assert len({pick_material(choices, seed, "room1") for seed in range(30)}) > 1
    assert pick_material([], 8, "room1") is None
