"""Tests for drawing a scene's sky and sunlight from visual settings."""

from egghunt.project_folders import VISUAL_SETTINGS_FILE
from scene_toolkit.scene.visual_settings import draw_visuals, load_visual_settings

SETTINGS = {
    "sun": {
        "azimuth": [0, 360],
        "elevation": 45,
        "colors": [[1.0, 0.9, 0.8], [0.9, 0.9, 1.0]],
        "intensity": [1000, 2000],
        "softness": 0.1,
    },
    "fill": {"colors": [[0.3, 0.4, 0.5]], "intensity": 500},
    "sky": {"top_colors": [[0.2, 0.4, 0.8]], "horizon_colors": [[0.9, 0.9, 0.9]], "intensity": [100, 200]},
    "room_lights": {"colors": [[1.0, 0.9, 0.7]], "intensity": [300, 400]},
}


def test_the_same_seed_draws_the_same_visuals() -> None:
    assert draw_visuals(SETTINGS, 8) == draw_visuals(SETTINGS, 8)
    assert draw_visuals(SETTINGS, 8) != draw_visuals(SETTINGS, 9)


def test_ranges_are_drawn_from_and_single_values_kept() -> None:
    for seed in range(20):
        visuals = draw_visuals(SETTINGS, seed)
        assert 0 <= visuals.sun_azimuth <= 360
        assert 1000 <= visuals.sun_intensity <= 2000
        assert visuals.sun_elevation == 45
        assert visuals.fill_intensity == 500
        assert visuals.sun_color in [(1.0, 0.9, 0.8), (0.9, 0.9, 1.0)]


def test_egghunt_settings_file_draws() -> None:
    visuals = draw_visuals(load_visual_settings(VISUAL_SETTINGS_FILE), 0)

    assert visuals.sun_intensity > visuals.sky_intensity > 0
