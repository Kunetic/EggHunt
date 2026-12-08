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
    model, data = build(with_leaf(layout, leaf="left_handed", swing="left"))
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


@pytest.mark.parametrize("leaf", ["left_handed", "right_handed"])
@pytest.mark.parametrize("swing", ["left", "right"])
def test_open_door_stands_out_toward_you_with_its_hinges_on_its_hand(layout: Layout, leaf: str, swing: str) -> None:
    model, data = build(with_leaf(layout, leaf=leaf, swing=swing, initial_state="open"))
    door = next(opening for opening in layout.openings if opening.type == "door")

    assert hinge_degrees(data) == pytest.approx(90)
    assert not is_latched(data, find_door_latches(model)[0])

    # Stand on the side the door opens to, facing it: the open leaf stands out toward you,
    # on your left for a left-handed door.
    toward_you = wall_left(model, data) * (1 if swing == "left" else -1)
    facing = -toward_you
    your_left = np.array([-facing[1], facing[0], 0.0])
    middle = data.geom("door1/panel").xpos - data.body("door1").xpos
    assert middle @ toward_you == pytest.approx(door.width / 2, abs=0.08)
    assert middle @ your_left * (1 if leaf == "left_handed" else -1) == pytest.approx(door.width / 2, abs=0.08)


def test_ajar_door_starts_unlatched_and_a_little_open(layout: Layout) -> None:
    model, data = build(with_leaf(layout, leaf="right_handed", swing="right", initial_state="ajar"))

    assert hinge_degrees(data) == pytest.approx(10)
    assert not is_latched(data, find_door_latches(model)[0])


def test_leaf_settings_are_checked(layout: Layout) -> None:
    with pytest.raises(ValueError, match="type must be"):
        check_layout(with_leaf(layout, leaf="middle"))
    with pytest.raises(ValueError, match="starts closed, ajar or open"):
        check_layout(with_leaf(layout, leaf="left_handed", initial_state="latched"))
    window = replace(layout, openings=[replace(opening, leaf="left_handed") for opening in layout.openings])
    with pytest.raises(ValueError, match="window can't have a leaf"):
        check_layout(window)


def test_leaf_is_a_door_property_and_saved(layout: Layout, tmp_path: Path) -> None:
    values = {"leaf": "right_handed", "swing": "right", "initial_state": "ajar", "width": 0.8}
    changed = set_properties(layout, "door1", values)
    door = next(opening for opening in changed.openings if opening.id == "door1")
    assert (door.leaf, door.swing, door.initial_state, door.width) == ("right_handed", "right", "ajar", 0.8)

    save_layout(changed, tmp_path / "environment.json")
    assert load_layout(tmp_path / "environment.json") == changed


def test_new_doors_come_with_a_leaf(layout: Layout) -> None:
    wall = layout.walls[2]
    start, end = layout.wall_ends(wall)
    door = add_opening(layout, "door", (start.x + end.x) / 2, (start.y + end.y) / 2, 0.2).openings[-1]
    window = add_opening(layout, "window", (start.x + end.x) / 2, (start.y + end.y) / 2, 0.2).openings[-1]

    assert (door.leaf, window.leaf) == ("left_handed", "none")
