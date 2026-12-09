"""Tests for the egg hunt task a generated apartment gets: eggs hidden in tops and drawers the robot can reach,
spread over different pieces, in a task the hunt loads."""

from dataclasses import replace
from pathlib import Path

import pytest

from egghunt.robot.door_access import read_floor, robot_door_check
from egghunt.robot.furniture_access import home_stretch, make_furniture_check
from egghunt.robot.robot_start import pick_robot_start
from egghunt.task.hunt_task import eggs_reachable, make_hunt_task
from egghunt.task.task_scene import egghunt_catalog, load_task_scene
from scene_toolkit.environment.environment_folder import environment_file, task_file
from scene_toolkit.generation.apartment_generator import generate_apartment
from scene_toolkit.generation.apartment_settings import load_settings
from scene_toolkit.generation.furnishing import furnish_apartment
from scene_toolkit.generation.furniture_rules import load_rules
from scene_toolkit.layout.layout_file import save_layout
from scene_toolkit.task.task_file import check_task, save_task

SETTINGS_FOLDER = Path(__file__).parent.parent / "data" / "generator_settings"
SETTINGS = load_settings(SETTINGS_FOLDER / "apartment.json")
RULES = load_rules(SETTINGS_FOLDER / "furniture.json")
CATALOG = egghunt_catalog()
CHECK = make_furniture_check(CATALOG)


def furnished(seed: int):
    apartment = generate_apartment(SETTINGS, seed, robot_door_check)

    return replace(apartment, layout=furnish_apartment(apartment, RULES, CATALOG, CHECK))


@pytest.mark.parametrize("seed", range(4))
def test_a_hunt_task_hides_eggs_in_reachable_tops_and_drawers_and_loads(seed, tmp_path):
    apartment = furnished(seed)
    task = make_hunt_task(apartment, pick_robot_start(apartment, CATALOG), CATALOG)

    check_task(task, apartment.layout)
    assert 1 <= len(task.volumes) <= 3
    slots = [(volume.anchor.object, volume.anchor.slot) for volume in task.volumes]
    assert all(slot == "top" or slot.startswith("drawer_") for _, slot in slots)
    assert len({piece for piece, _ in slots}) == len(slots)
    assert all(volume.prefabs == {"egg": 1.0} and volume.count == (1, 1) for volume in task.volumes)

    floor = read_floor(apartment.layout, CATALOG)
    assert eggs_reachable(apartment.layout, task, CATALOG, floor, home_stretch(floor, apartment.rooms))

    # The hunt loads it from the files, with one egg per volume.
    save_layout(apartment.layout, environment_file(tmp_path))
    (tmp_path / "tasks").mkdir()
    save_task(task, task_file(tmp_path, "hunt"))
    scene = load_task_scene(task_file(tmp_path, "hunt"))
    scene.spec.compile()
    assert len(scene.eggs) == len(task.volumes)


def test_the_same_apartment_gives_the_same_hunt_task():
    apartment = furnished(1)
    start = pick_robot_start(apartment, CATALOG)

    assert make_hunt_task(apartment, start, CATALOG) == make_hunt_task(apartment, start, CATALOG)
