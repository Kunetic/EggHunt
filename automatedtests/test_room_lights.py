"""Tests for ceiling lights: how many hang in a room and where, and that the scene gives them the drawn color and
brightness."""

from pathlib import Path

import numpy as np
import pytest

from egghunt.task.task_scene import egghunt_catalog, egghunt_visuals
from scene_toolkit.generation.apartment_generator import generate_apartment
from scene_toolkit.generation.apartment_settings import load_settings
from scene_toolkit.generation.furnishing import furnish_apartment
from scene_toolkit.generation.furniture_rules import load_rules
from scene_toolkit.generation.plan_geometry import Rect
from scene_toolkit.generation.room_lights import light_spots
from scene_toolkit.layout.placed_objects import CeilingAnchor
from scene_toolkit.scene.scene_builder import CEILING_GROUP, CLASSIC_ROOM_LIGHT_SHARE, build_scene
from scene_toolkit.scene.visual_settings import ROOM_LIGHT

SETTINGS_FOLDER = Path(__file__).parent.parent / "data" / "generator_settings"
CATALOG = egghunt_catalog()


def test_a_small_room_gets_one_light_in_its_middle():
    assert light_spots(Rect(0.0, 0.0, 2.0, 3.0), 12.0) == [(1.0, 1.5)]


def test_a_long_room_gets_lights_spread_along_its_longer_side():
    assert light_spots(Rect(0.0, 0.0, 9.0, 4.0), 12.0) == [(1.5, 2.0), (4.5, 2.0), (7.5, 2.0)]
    assert light_spots(Rect(0.0, 0.0, 3.0, 8.0), 12.0) == [(1.5, 2.0), (1.5, 6.0)]


@pytest.fixture(scope="module")
def apartment():
    """A furnished apartment, with its lights."""

    apartment = generate_apartment(load_settings(SETTINGS_FOLDER / "apartment.json"), 3)

    return apartment, furnish_apartment(apartment, load_rules(SETTINGS_FOLDER / "furniture.json"), CATALOG)


def test_every_room_part_has_a_lamp_on_the_ceiling(apartment):
    rooms, layout = apartment[0].rooms, apartment[1]
    lamps = [item for item in layout.objects if item.prefab == "ceiling_lamp"]

    assert all(isinstance(lamp.anchor, CeilingAnchor) for lamp in lamps)
    for room in rooms:
        for part in room.parts:
            assert any(part.x0 < lamp.anchor.x < part.x1 and part.y0 < lamp.anchor.y < part.y1 for lamp in lamps)


def test_room_lights_take_the_drawn_color_and_brightness_and_shades_hide_with_the_ceiling(apartment):
    visuals = egghunt_visuals(5)
    model = build_scene(apartment[1], CATALOG, visuals=visuals).spec.compile()

    lights = [index for index in range(model.nlight) if model.light(index).name.endswith(ROOM_LIGHT)]
    assert len(lights) == sum(item.prefab == "ceiling_lamp" for item in apartment[1].objects)
    for index in lights:
        assert np.allclose(model.light_diffuse[index], CLASSIC_ROOM_LIGHT_SHARE * np.array(visuals.room_light_color))
        assert model.light_intensity[index] == pytest.approx(visuals.room_light_intensity)
    assert model.geom("lamp1/shade").group == CEILING_GROUP
