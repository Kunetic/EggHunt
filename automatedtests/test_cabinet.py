"""Tests for the cabinet prefab: its drawers stay shut, slide open when pulled, and stop at their limit."""

import mujoco
import pytest

from scene_toolkit.prefabs.builders.cabinet import build_cabinet
from scene_toolkit.prefabs.builders.drawers import HANDLE_GAP, OPENING_SHARE
from scene_toolkit.prefabs.prefab_loader import place_prefab

SIZE = [0.8, 0.45, 0.9]
PULL = 20.0  # Newtons; a firm pull on a drawer's handle.


def placed_cabinet(drawers: int = 3) -> tuple[mujoco.MjModel, mujoco.MjData]:
    """Place a cabinet on a floor and return the compiled model and its data."""

    scene = mujoco.MjSpec()
    scene.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_PLANE, size=[3, 3, 0.1])
    place_prefab(scene, build_cabinet(SIZE, drawers), "cabinet1", (0.0, 0.0, 0.0), 0.0)
    model = scene.compile()

    return model, mujoco.MjData(model)


def pull_drawer(model: mujoco.MjModel, data: mujoco.MjData, drawer: str, seconds: float) -> None:
    """Pull a drawer straight out of the cabinet's front for a while."""

    data.body(drawer).xfrc_applied[1] = -PULL
    mujoco.mj_step(model, data, nstep=int(seconds / model.opt.timestep))
    data.body(drawer).xfrc_applied[:] = 0.0


def test_each_drawer_has_a_slide_and_a_slot() -> None:
    model, _ = placed_cabinet(drawers=4)
    sites = {model.site(index).name for index in range(model.nsite)}

    for number in range(1, 5):
        assert model.joint(f"cabinet1/drawer_{number}_slide").type == mujoco.mjtJoint.mjJNT_SLIDE
        assert f"cabinet1/slot_drawer_{number}" in sites
    assert "cabinet1/slot_top" in sites


def test_drawer_slots_name_their_drawer() -> None:
    scene = mujoco.MjSpec()
    cabinet = place_prefab(scene, build_cabinet(SIZE, 3), "cabinet1", (0.0, 0.0, 0.0), 0.0)

    assert cabinet.slots["drawer_2"].moving_part == "drawer_2"
    assert cabinet.slots["top"].moving_part is None


def test_handle_bar_stands_off_the_front_on_posts() -> None:
    model, data = placed_cabinet()
    mujoco.mj_forward(model, data)

    # The cabinet's front faces -y; the drawer's body sits on the front's outer face.
    front_y = data.body("cabinet1/drawer_1").xpos[1]
    bar = model.geom("cabinet1/drawer_1_handle")
    bar_back_y = data.geom("cabinet1/drawer_1_handle").xpos[1] + bar.size[1]
    assert front_y - bar_back_y == pytest.approx(HANDLE_GAP)
    for index in (0, 1):
        post_y = data.geom(f"cabinet1/drawer_1_handle_post_{index}").xpos[1]
        assert bar_back_y < post_y < front_y


def test_drawers_are_numbered_from_the_top() -> None:
    model, data = placed_cabinet()
    mujoco.mj_forward(model, data)

    heights = [data.body(f"cabinet1/drawer_{number}").xpos[2] for number in (1, 2, 3)]
    assert heights == sorted(heights, reverse=True)


def test_drawers_stay_shut_when_left_alone() -> None:
    model, data = placed_cabinet()
    mujoco.mj_step(model, data, nstep=int(2.0 / model.opt.timestep))

    for number in (1, 2, 3):
        assert data.joint(f"cabinet1/drawer_{number}_slide").qpos[0] == pytest.approx(0.0, abs=0.002)


def test_pulled_drawer_slides_out_and_the_others_stay() -> None:
    model, data = placed_cabinet()
    pull_drawer(model, data, "cabinet1/drawer_2", seconds=0.5)

    assert data.joint("cabinet1/drawer_2_slide").qpos[0] > 0.05
    assert data.joint("cabinet1/drawer_1_slide").qpos[0] == pytest.approx(0.0, abs=0.002)
    assert data.joint("cabinet1/drawer_3_slide").qpos[0] == pytest.approx(0.0, abs=0.002)


def test_drawer_stops_at_its_limit() -> None:
    model, data = placed_cabinet()
    pull_drawer(model, data, "cabinet1/drawer_1", seconds=4.0)

    limit = OPENING_SHARE * SIZE[1]
    assert data.joint("cabinet1/drawer_1_slide").qpos[0] == pytest.approx(limit, abs=0.01)


def test_thing_in_a_drawer_rides_along() -> None:
    model, data = placed_cabinet_with_box_in_drawer()
    mujoco.mj_step(model, data, nstep=int(0.5 / model.opt.timestep))
    start_y = data.body("box").xpos[1]

    pull_drawer(model, data, "cabinet1/drawer_1", seconds=1.0)

    moved = start_y - data.body("box").xpos[1]
    assert moved == pytest.approx(data.joint("cabinet1/drawer_1_slide").qpos[0], abs=0.02)


def placed_cabinet_with_box_in_drawer() -> tuple[mujoco.MjModel, mujoco.MjData]:
    """Place a cabinet, and a small loose box resting in its top drawer."""

    scene = mujoco.MjSpec()
    scene.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_PLANE, size=[3, 3, 0.1])
    cabinet = place_prefab(scene, build_cabinet(SIZE, 3), "cabinet1", (0.0, 0.0, 0.0), 0.0)

    slot = cabinet.slots["drawer_1"]
    bottom_z = slot.center[2] - slot.half_size[2]
    box = scene.worldbody.add_body(name="box", pos=[slot.center[0], slot.center[1], bottom_z + 0.03])
    box.add_freejoint()
    box.add_geom(type=mujoco.mjtGeom.mjGEOM_BOX, size=[0.03, 0.03, 0.025], mass=0.2)
    model = scene.compile()

    return model, mujoco.MjData(model)
