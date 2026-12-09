"""Tests for where the robot starts in a generated apartment: just inside the front door, on floor it can reach,
facing into the apartment, and written as a task the viewer opens."""

import math
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from egghunt.robot.door_access import read_floor, robot_door_check
from egghunt.robot.furniture_access import home_stretch, in_room, on_home
from egghunt.robot.robot_start import pick_robot_start
from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.environment.environment_folder import environment_file, task_file
from scene_toolkit.generation.apartment_generator import generate_apartment
from scene_toolkit.generation.apartment_settings import load_settings
from scene_toolkit.generation.furnishing import furnish_apartment
from scene_toolkit.generation.furniture_rules import load_rules
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.task.task_file import check_task, load_task

PROJECT = Path(__file__).parent.parent
SETTINGS_FOLDER = PROJECT / "data" / "generator_settings"
SETTINGS = load_settings(SETTINGS_FOLDER / "apartment.json")
RULES = load_rules(SETTINGS_FOLDER / "furniture.json")
CATALOG = egghunt_catalog()


def furnished(seed: int):
    apartment = generate_apartment(SETTINGS, seed, robot_door_check)

    return replace(apartment, layout=furnish_apartment(apartment, RULES, CATALOG))


@pytest.mark.parametrize("seed", range(6))
def test_the_robot_starts_inside_the_front_door_on_reachable_floor_facing_in(seed):
    apartment = furnished(seed)
    start = pick_robot_start(apartment, CATALOG)

    floor = read_floor(apartment.layout, CATALOG)
    door = floor.doors[apartment.front_door]
    assert on_home(floor, home_stretch(floor, apartment.rooms), (start.x, start.y))
    assert any(in_room((start.x, start.y), room) for room in apartment.rooms)
    assert math.dist((start.x, start.y), door.middle) < 3.0

    # It faces away from the front door: its heading points the way from the doorway to the robot.
    heading = (math.cos(math.radians(start.rotation)), math.sin(math.radians(start.rotation)))
    away = (start.x - door.middle[0], start.y - door.middle[1])
    assert heading[0] * away[0] + heading[1] * away[1] > 0


def test_the_same_apartment_gives_the_same_start():
    apartment = furnished(2)

    assert pick_robot_start(apartment, CATALOG) == pick_robot_start(apartment, CATALOG)


def test_the_script_writes_a_hunt_task_for_every_apartment(tmp_path):
    script = PROJECT / "scripts" / "generate_layouts.py"
    subprocess.run(
        [sys.executable, str(script), "--count", "2", "--out", str(tmp_path)], check=True, capture_output=True
    )

    for seed in range(2):
        folder = tmp_path / f"seed_{seed}"
        task = load_task(task_file(folder, "hunt"))
        check_task(task, load_layout(environment_file(folder)))
        assert task.seed == seed
        assert not task.objects
        assert task.volumes
