"""Tests for the egg hunt task a generated apartment gets: eggs hidden in tops and drawers the robot can reach,
spread over different pieces, in a task the hunt loads."""

from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np
import pytest

from egghunt.prefabs.egg import EGG_RADIUS
from egghunt.robot.door_access import read_floor, robot_door_check
from egghunt.robot.furniture_access import home_stretch, make_furniture_check
from egghunt.robot.robot_start import pick_robot_start
from egghunt.task.hunt_task import DEEPEST_DRAWER_EGG, FINGER_ROOM, eggs_reachable, make_hunt_task
from egghunt.task.task_scene import egghunt_catalog, load_task_scene
from egghunt.world.sim_reader import read_world_state
from scene_toolkit.environment.environment_folder import environment_file, task_file
from scene_toolkit.generation.apartment_generator import generate_apartment
from scene_toolkit.generation.apartment_settings import load_settings
from scene_toolkit.generation.furnishing import furnish_apartment
from scene_toolkit.generation.furniture_rules import load_rules
from scene_toolkit.layout.layout_file import save_layout
from scene_toolkit.placement.poses import resolve_poses
from scene_toolkit.spawning.spawner import host_slot
from scene_toolkit.task.task_file import check_task, save_task

SETTINGS_FOLDER = Path(__file__).parent.parent / "data" / "generator_settings"
SETTINGS = load_settings(SETTINGS_FOLDER / "apartment.json")
RULES = load_rules(SETTINGS_FOLDER / "furniture.json")
CATALOG = egghunt_catalog()
CHECK = make_furniture_check(CATALOG)


def furnished(seed: int):
    apartment = generate_apartment(SETTINGS, seed, robot_door_check)

    return replace(apartment, layout=furnish_apartment(apartment, RULES, CATALOG, CHECK))


# Seed 8 has an egg in a kitchen counter's drawer, deeper than the arm pulls it out.
@pytest.mark.parametrize("seed", [0, 1, 2, 3, 8])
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
    model = scene.spec.compile()
    assert len(scene.eggs) == len(task.volumes)

    # An egg in a drawer lies near enough the front to come out far enough with the drawer pulled as far as the arm
    # pulls it.
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    world = read_world_state(model, data, scene.tracked())
    # It also keeps clear of the drawer's walls, for the fingers, which may come down beside it toward any of them.
    layout = apartment.layout
    poses = resolve_poses(layout, layout.objects, CATALOG)
    for egg in scene.eggs:
        if egg.drawer:
            behind_face = -world.find_drawer(egg.drawer).out_of_furniture(*egg.position[:2])
            assert behind_face <= DEEPEST_DRAWER_EGG

            piece, drawer = egg.drawer.split("/")
            host = next(item for item in layout.objects if item.id == piece)
            slot = host_slot(CATALOG, host, poses[piece], drawer)
            local = slot.rotation.T @ (np.array(egg.position) - slot.center)
            room = slot.half_size[:2] - np.abs(local[:2])
            assert min(room) >= FINGER_ROOM + EGG_RADIUS - 0.001


def test_the_same_apartment_gives_the_same_hunt_task():
    apartment = furnished(1)
    start = pick_robot_start(apartment, CATALOG)

    assert make_hunt_task(apartment, start, CATALOG) == make_hunt_task(apartment, start, CATALOG)
