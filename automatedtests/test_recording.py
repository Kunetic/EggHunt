"""Tests for the helpers that record videos: a camera path that eases from start to end, and a clean screen."""

import pytest

from scene_toolkit.editor.recording import CameraPath, CameraPose, camera_pose, clean_config, next_index

PATH = CameraPath(azimuth=(200.0, 270.0), elevation=(-55.0, -45.0), distance=(1.2, 1.0), duration=20.0)


def test_the_path_starts_and_ends_at_its_values_and_holds_them_outside_its_time() -> None:
    assert camera_pose(PATH, 0.0) == CameraPose(200.0, -55.0, 1.2)
    assert camera_pose(PATH, -3.0) == CameraPose(200.0, -55.0, 1.2)
    assert camera_pose(PATH, 20.0) == CameraPose(270.0, -45.0, 1.0)
    assert camera_pose(PATH, 90.0) == CameraPose(270.0, -45.0, 1.0)


def test_the_path_is_halfway_in_the_middle_and_slow_at_its_ends() -> None:
    middle = camera_pose(PATH, 10.0)
    assert middle.azimuth == pytest.approx(235.0)
    assert middle.elevation == pytest.approx(-50.0)
    assert middle.distance == pytest.approx(1.1)

    # A tenth of the way in, the camera has covered under a tenth of its way, and likewise a tenth from the end.
    assert camera_pose(PATH, 2.0).azimuth - 200.0 < 7.0
    assert 270.0 - camera_pose(PATH, 18.0).azimuth < 7.0


def test_a_looping_path_starts_over_when_it_ends() -> None:
    assert camera_pose(PATH, 25.0, loop=True) == camera_pose(PATH, 5.0)
    assert camera_pose(PATH, 20.0, loop=True) == camera_pose(PATH, 0.0)


def test_the_clean_screen_hides_every_panel() -> None:
    config = clean_config()

    assert not any(
        [
            config.show_info,
            config.show_profiler,
            config.show_console,
            config.show_options,
            config.show_toolbar,
            config.show_view_gizmo,
            config.show_status_bar,
            config.show_inspector,
        ]
    )


def test_the_camera_looks_at_a_height_above_the_floor() -> None:
    assert PATH.look_height == 0.0
    assert CameraPath((0.0, 1.0), (-55.0, -55.0), (1.0, 1.0), 10.0, look_height=0.8).look_height == 0.8


def test_a_playlist_steps_on_and_then_wraps_around_or_stays_on_the_last() -> None:
    assert [next_index(index, 3, loop=True) for index in range(3)] == [1, 2, 0]
    assert [next_index(index, 3, loop=False) for index in range(3)] == [1, 2, 2]
