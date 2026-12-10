"""Tests for finishing rooms: their floors, and paint or wallpaper on the walls around them."""

import json
from dataclasses import replace
from pathlib import Path

import mujoco
import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.layout.layout_file import Layout, Node, Room, Wall, layout_to_dict, load_layout
from scene_toolkit.scene.room_finishes import LAYER_THICKNESS
from scene_toolkit.scene.scene_builder import WALL_GROUP, build_scene
from scene_toolkit.scene.visual_settings import MaterialChoices, SceneVisuals

TEST_ROOM = Path(__file__).parent / "data" / "test_room" / "environment.json"
CHOICES = MaterialChoices(
    ground=["grass"],
    floor={"default": ["oak_planks"]},
    wall={"bedroom": ["paint_sage"]},
    furniture={"table": ["walnut"]},
)


@pytest.fixture(scope="module")
def model() -> mujoco.MjModel:
    """Build the test room as one bedroom, its walls running counterclockwise round it."""

    layout = replace(load_layout(TEST_ROOM), rooms=[Room("bedroom", "bedroom", [(0.0, 0.0, 4.0, 5.0)])])

    return build_scene(layout, egghunt_catalog(), visuals=SceneVisuals(materials=CHOICES, seed=3)).spec.compile()


def geom_names(model: mujoco.MjModel) -> set[str]:
    return {model.geom(index).name for index in range(model.ngeom)}


def test_a_room_gets_its_floor_and_the_ground_its_own(model: mujoco.MjModel) -> None:
    floor = model.geom("floor_bedroom_0")

    assert model.material(floor.matid[0]).name == "oak_planks"
    assert model.material(model.geom("floor").matid[0]).name == "grass"
    assert floor.contype == 0
    assert floor.conaffinity == 0


def test_only_the_wall_sides_facing_the_room_are_finished(model: mujoco.MjModel) -> None:
    names = geom_names(model)
    finishes = {name for name in names if "_finish_" in name}

    # The walls run counterclockwise, so their left sides face into the room.
    assert finishes
    assert all("_left_" in name for name in finishes)
    for name in finishes:
        layer = model.geom(name)
        assert model.material(layer.matid[0]).name == "paint_sage"
        assert layer.group == WALL_GROUP
        assert layer.contype == 0


def test_the_finish_is_cut_around_the_door_and_faces_the_room(model: mujoco.MjModel) -> None:
    # The door wall runs along x at y = 0: beside the door, above it, and on its other side.
    pieces = [name for name in geom_names(model) if name.startswith("w1_left_finish_")]
    assert len(pieces) == 3

    # Each piece's z axis, the side a texture covers, points into the room (+y).
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    for name in pieces:
        assert data.geom_xmat[model.geom(name).id].reshape(3, 3)[:, 2] == pytest.approx([0, 1, 0], abs=1e-9)


def test_each_material_is_in_the_scene_once(model: mujoco.MjModel) -> None:
    names = [model.material(index).name for index in range(model.nmat)]

    assert len(names) == len(set(names))


def test_furniture_gets_a_material_for_its_prefab(model: mujoco.MjModel) -> None:
    assert model.material(model.geom("table1/top").matid[0]).name == "walnut"


def test_an_object_that_names_its_material_keeps_it() -> None:
    layout = load_layout(TEST_ROOM)
    objects = [replace(item, params={**item.params, "material": "white_paint"}) for item in layout.objects]
    visuals = SceneVisuals(materials=CHOICES, seed=3)
    model = build_scene(replace(layout, objects=objects), egghunt_catalog(), visuals=visuals).spec.compile()

    assert model.material(model.geom("table1/top").matid[0]).name == "white_paint"


def test_rooms_are_saved_with_the_layout(tmp_path: Path) -> None:
    layout = replace(
        load_layout(TEST_ROOM), rooms=[Room("hall", "hallway", [(0.0, 0.0, 4.0, 2.0), (0.0, 2.0, 1.0, 5.0)])]
    )
    path = tmp_path / "environment.json"
    path.write_text(json.dumps(layout_to_dict(layout)))

    assert load_layout(path).rooms == layout.rooms
    assert load_layout(path).rooms[0].contains(0.5, 4.0)
    assert not load_layout(path).rooms[0].contains(3.0, 4.0)


def test_finishes_reach_over_the_post_at_an_outside_corner_only() -> None:
    # An L-shaped room, its walls running counterclockwise round it; at (2, 2) its corner juts into the room.
    nodes = {
        name: Node(name, x, y)
        for name, x, y in [("a", 0, 0), ("b", 4, 0), ("c", 4, 2), ("d", 2, 2), ("e", 2, 4), ("f", 0, 4)]
    }
    walls = [Wall(f"w{index}", start, end, 0.2, 2.5) for index, (start, end) in enumerate(zip("abcdef", "bcdefa"))]
    room = Room("bedroom", "bedroom", [(0.0, 0.0, 4.0, 2.0), (0.0, 2.0, 2.0, 4.0)])
    layout = replace(Layout(nodes, walls, [], [], [], 0), rooms=[room])
    model = build_scene(layout, egghunt_catalog(), visuals=SceneVisuals(materials=CHOICES, seed=3)).spec.compile()
    reach = 0.1 + LAYER_THICKNESS  # Half the post, and the other wall's layer.

    # The wall from c to d runs along -x at y = 2; it reaches past d over the post, but stops at c.
    layer = model.geom("w2_left_finish_0")
    assert layer.pos[0] - layer.size[0] == pytest.approx(2 - reach)
    assert layer.pos[0] + layer.size[0] == pytest.approx(4)
