"""Tests for placing prefabs in a scene: names, free movement and where their slots end up."""

import math

import mujoco
import pytest

from scene_toolkit.prefabs.builders.table import build_table
from scene_toolkit.prefabs.prefab_loader import place_prefab
from scene_toolkit.prefabs.slots import find_slots

BALL_XML = """<mujoco><worldbody>
  <body name="ball"><freejoint/><geom name="shell" type="sphere" size="0.05"/></body>
</worldbody></mujoco>"""
BAD_SLOT_XML = """<mujoco><worldbody>
  <body name="shelf"><geom type="box" size="0.2 0.2 0.01"/><site name="slot_top" size="0.1"/></body>
</worldbody></mujoco>"""


def scene_with_floor() -> mujoco.MjSpec:
    scene = mujoco.MjSpec()
    scene.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_PLANE, size=[5, 5, 0.1])

    return scene


def test_placed_parts_are_named_after_the_id() -> None:
    scene = scene_with_floor()
    place_prefab(scene, build_table([1.0, 0.5, 0.7]), "table1", (0.0, 0.0, 0.0), 0.0)
    place_prefab(scene, build_table([1.0, 0.5, 0.7]), "table2", (2.0, 0.0, 0.0), 0.0)
    model = scene.compile()

    assert model.body("table1").id > 0 and model.body("table2").id > 0
    assert model.geom("table2/top").bodyid == model.body("table2").id


def test_prefab_with_a_free_joint_falls_onto_the_floor() -> None:
    scene = scene_with_floor()
    place_prefab(scene, mujoco.MjSpec.from_string(BALL_XML), "ball1", (1.0, 2.0, 0.5), 0.0)
    model = scene.compile()
    data = mujoco.MjData(model)

    mujoco.mj_step(model, data, nstep=1000)

    assert data.body("ball1").xpos == pytest.approx((1.0, 2.0, 0.05), abs=0.005)


def test_slots_follow_the_placed_prefab() -> None:
    scene = scene_with_floor()
    table = place_prefab(scene, build_table([1.0, 0.5, 0.7]), "table1", (2.0, 1.0, 0.0), math.radians(90))
    top = table.slots["top"]

    # The table is turned a quarter, so its width now runs along y.
    assert top.center[:2] == pytest.approx((2.0, 1.0))
    assert top.center[2] - top.half_size[2] == pytest.approx(0.7)
    assert top.rotation[:, 0] == pytest.approx((0.0, 1.0, 0.0), abs=1e-9)
    assert top.half_size[:2] == pytest.approx((0.5, 0.25))


def test_slot_must_be_a_box() -> None:
    with pytest.raises(ValueError, match="must be a box"):
        find_slots(mujoco.MjSpec.from_string(BAD_SLOT_XML))
