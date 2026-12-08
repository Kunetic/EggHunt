"""Tests for doors: their frames, leaves that swing the right way, and the latch rule."""

import math
from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np
import pytest

from scene_toolkit.layout.item_edits import add_opening
from scene_toolkit.layout.layout_file import Layout, check_layout, load_layout, save_layout
from scene_toolkit.layout.property_edits import set_properties
from scene_toolkit.scene.door_latches import find_door_latches, is_latched, update_latches
from scene_toolkit.scene.doors import add_doors
from scene_toolkit.scene.scene_builder import add_walls

DATA = Path(__file__).parent / "data"
PUSH = 40.0  # Newtons on the leaf.
PRESS = 20.0  # Newtons down on the lever's end.


@pytest.fixture
def layout() -> Layout:
    return load_layout(DATA / "test_room" / "environment.json")


def with_leaf(layout: Layout, **leaf: str) -> Layout:
    """Return the layout with its door given a leaf."""

    openings = [replace(opening, **leaf) if opening.type == "door" else opening for opening in layout.openings]
    return replace(layout, openings=openings)


def build(layout: Layout) -> tuple[mujoco.MjModel, mujoco.MjData]:
    """Build the walls and doors alone, and compile them."""

    check_layout(layout)
    spec = mujoco.MjSpec()
    add_walls(spec, layout)
    add_doors(spec, layout)
    model = spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    return model, data


def wall_left(model: mujoco.MjModel, data: mujoco.MjData) -> np.ndarray:
    """The direction to the left side of the door's wall."""

    return data.body("door1").xmat.reshape(3, 3)[:, 1].copy()


def simulate(model: mujoco.MjModel, data: mujoco.MjData, seconds: float, push: float = 0.0, press: float = 0.0) -> None:
    """Step the door, pushing the leaf toward the wall's left and pressing the lever, with the latch rule running."""

    latches = find_door_latches(model)
    left = wall_left(model, data)
    leaf, lever = model.body("door1/leaf").id, model.body("door1/lever").id
    for _ in range(int(seconds / model.opt.timestep)):
        data.qfrc_applied[:] = 0
        if push:
            mujoco.mj_applyFT(model, data, left * push, np.zeros(3), data.xipos[leaf], leaf, data.qfrc_applied)
        if press:
            end = data.xpos[lever] + data.xmat[lever].reshape(3, 3) @ np.array([-0.11, 0, 0])
            mujoco.mj_applyFT(model, data, np.array([0, 0, -press]), np.zeros(3), end, lever, data.qfrc_applied)
        mujoco.mj_step(model, data)
        update_latches(data, latches)


def hinge_degrees(data: mujoco.MjData) -> float:
    return math.degrees(data.joint("door1/hinge").qpos[0])


def test_every_door_gets_a_frame_and_windows_none(layout: Layout) -> None:
    model, _ = build(layout)

    assert model.geom("door1/lining_head").bodyid == model.body("door1").id
    assert model.geom("door1/casing_1_head") is not None
    assert all(not name.startswith("window1/") for name in (model.geom(i).name for i in range(model.ngeom)))
    assert find_door_latches(model) == []


def test_latched_door_opens_only_with_the_lever_pressed(layout: Layout) -> None:
    model, data = build(with_leaf(layout, leaf="start", swing="left"))
    latch = find_door_latches(model)[0]

    simulate(model, data, 1.0, push=PUSH)
    assert abs(hinge_degrees(data)) < 1 and is_latched(data, latch)

    simulate(model, data, 0.5, press=PRESS)
    assert not is_latched(data, latch)
    simulate(model, data, 1.0, push=PUSH, press=PRESS)
    assert hinge_degrees(data) > 30

    # Pulled shut with the lever let go, it latches again.
    simulate(model, data, 4.0, push=-PUSH / 2)
    assert is_latched(data, latch)


@pytest.mark.parametrize("leaf", ["start", "end"])
@pytest.mark.parametrize("swing", ["left", "right"])
def test_open_leaf_stands_out_to_its_side_from_its_hinge(layout: Layout, leaf: str, swing: str) -> None:
    model, data = build(with_leaf(layout, leaf=leaf, swing=swing, start="open"))
    door = next(opening for opening in layout.openings if opening.type == "door")

    assert hinge_degrees(data) == pytest.approx(90)
    assert not find_door_latches(model) or not is_latched(data, find_door_latches(model)[0])

    # The panel's middle is out to the swing side, by about half the door's width, near the hinge's jamb.
    middle = data.geom("door1/panel").xpos - data.body("door1").xpos
    out = middle @ wall_left(model, data) * (1 if swing == "left" else -1)
    along = middle @ data.body("door1").xmat.reshape(3, 3)[:, 0] * (1 if leaf == "end" else -1)
    assert out == pytest.approx(door.width / 2, abs=0.08)
    assert along == pytest.approx(door.width / 2, abs=0.08)


def test_ajar_door_starts_unlatched_and_a_little_open(layout: Layout) -> None:
    model, data = build(with_leaf(layout, leaf="end", swing="right", start="ajar"))

    assert hinge_degrees(data) == pytest.approx(10)
    assert not is_latched(data, find_door_latches(model)[0])


def test_leaf_settings_are_checked(layout: Layout) -> None:
    with pytest.raises(ValueError, match="leaf must be"):
        check_layout(with_leaf(layout, leaf="middle"))
    window = replace(layout, openings=[replace(opening, leaf="start") for opening in layout.openings])
    with pytest.raises(ValueError, match="window can't have a leaf"):
        check_layout(window)


def test_leaf_is_a_door_property_and_saved(layout: Layout, tmp_path: Path) -> None:
    changed = set_properties(layout, "door1", {"leaf": "end", "swing": "right", "start": "ajar", "width": 0.8})
    door = next(opening for opening in changed.openings if opening.id == "door1")
    assert (door.leaf, door.swing, door.start, door.width) == ("end", "right", "ajar", 0.8)

    save_layout(changed, tmp_path / "environment.json")
    assert load_layout(tmp_path / "environment.json") == changed


def test_new_doors_come_with_a_leaf(layout: Layout) -> None:
    wall = layout.walls[2]
    start, end = layout.wall_ends(wall)
    door = add_opening(layout, "door", (start.x + end.x) / 2, (start.y + end.y) / 2, 0.2).openings[-1]
    window = add_opening(layout, "window", (start.x + end.x) / 2, (start.y + end.y) / 2, 0.2).openings[-1]

    assert (door.leaf, window.leaf) == ("start", "none")
