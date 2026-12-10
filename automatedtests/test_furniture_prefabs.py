"""Tests for the furniture prefabs: each builds, stands where it should, and has the slots things go in."""

import mujoco
import pytest

from egghunt.task.task_scene import egghunt_catalog
from egghunt.world.sim_reader import find_drawers
from scene_toolkit.prefabs.builders.drawers import OPENING_SHARE
from scene_toolkit.prefabs.builders.kitchen_counter import OVERHANG

CATALOG = egghunt_catalog()


@pytest.mark.parametrize(
    "name, footprint, height, slots",
    [
        ("couch", (-1.0, 1.0, -0.45, 0.45), 0.85, {"seat"}),
        ("chair", (-0.225, 0.225, -0.25, 0.25), 0.9, {"seat"}),
        ("bookcase", (-0.4, 0.4, -0.16, 0.16), 1.8, {"shelf_1", "shelf_2", "shelf_3", "shelf_4", "shelf_5", "top"}),
        ("bed", (-0.8, 0.8, -1.05, 1.05), 1.0, {"top"}),
        ("wardrobe", (-0.5, 0.5, -0.33, 0.3), 2.0, {"top"}),
    ],
)
def test_furniture_has_its_size_and_slots(name, footprint, height, slots):
    info = CATALOG.describe(name, None)

    assert info.footprint == pytest.approx(footprint, abs=0.005)
    assert info.height == pytest.approx(height, abs=0.005)
    assert set(info.slots) == slots
    assert not info.movable


def test_shelves_sit_one_above_the_other_inside_the_bookcase():
    info = CATALOG.describe("bookcase", None)
    floors = [info.slots[f"shelf_{n}"].center[2] - info.slots[f"shelf_{n}"].half_size[2] for n in range(1, 6)]

    assert floors == sorted(floors)
    assert all(0 < floor < info.height for floor in floors)


def test_the_kitchen_counter_has_a_drawer_per_unit_and_row_that_slides_out():
    spec = CATALOG.load("kitchen_counter", {"size": [1.8, 0.62, 0.9], "units": 3, "drawers": 2})
    model = spec.compile()
    drawers = find_drawers(model)

    assert len(drawers) == 6
    unit_depth = 0.62 - OVERHANG
    assert all(model.jnt_range[joint][1] == pytest.approx(OPENING_SHARE * unit_depth) for _, joint, _ in drawers)

    # A pull on a drawer's handle slides it out.
    data = mujoco.MjData(model)
    body, joint, _ = drawers[0]
    for _ in range(500):
        data.xfrc_applied[body] = [0, -20, 0, 0, 0, 0]
        mujoco.mj_step(model, data)
    assert data.qpos[model.jnt_qposadr[joint]] > 0.1


def test_the_kitchen_counter_worktop_is_a_slot():
    info = CATALOG.describe("kitchen_counter", None)

    assert {"top", "drawer_1", "drawer_12"} <= set(info.slots)
    assert info.slots["top"].center[2] - info.slots["top"].half_size[2] == pytest.approx(0.9)


@pytest.mark.parametrize(
    "name, part, keeps_color",
    [
        ("table", "top", None),
        ("chair", "seat", None),
        ("couch", "cushion", None),
        ("bookcase", "back", None),
        ("bed", "headboard", "mattress"),
        ("wardrobe", "door_0", "handle_0"),
        ("cabinet", "drawer_1_front", "drawer_1_handle"),
        ("kitchen_counter", "drawer_1_front", "worktop"),
    ],
)
def test_a_material_covers_the_main_parts_and_spares_the_rest(name, part, keeps_color):
    model = CATALOG.load(name, {"material": "walnut"}).compile()

    assert model.material(model.geom(part).matid[0]).name == "walnut"
    if keeps_color:
        assert model.geom(keeps_color).matid[0] == -1
    # Without a material, nothing uses one.
    assert set(CATALOG.load(name).compile().geom_matid) == {-1}
