"""Makes an egg hunt task for a generated, furnished apartment: where the robot starts, and volumes that hide eggs.

The eggs go in slots the furnishing gave volumes for props, which the robot's furniture check already found
reachable (see robot/furniture_access.py): tops and drawers, spread over the rooms where it can. Shelves are left
out for now, since the shelf above may be in the arm's way.
The hunt reaches for an egg on a top across the slot edge nearest to it (see egg_reach.py), which for a piece
against a wall may be its back. So the task is filled once, the way a hunt fills it, and every egg on a top must
have the spot the robot parks at to reach it on floor the robot can get to; an egg spot that fails is swapped for
another. An egg in a drawer needs no more: the check already made sure its drawer can be pulled open.
"""

import random

from egghunt.robot.door_access import Floor, read_floor
from egghunt.robot.furniture_access import home_stretch, on_home
from egghunt.robot.states.targets import STANCE_EXTENSION
from egghunt.robot.stretch_geometry import ARM_SIDE_REACH
from egghunt.task.egg_reach import EGG_PREFAB, find_egg_targets
from scene_toolkit.generation.apartment_generator import GeneratedApartment
from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.layout.placed_objects import ObjectAnchor
from scene_toolkit.layout.volumes import Volume
from scene_toolkit.placement.poses import resolve_poses
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.scene.scene_builder import build_scene
from scene_toolkit.spawning.filling import fill_volumes
from scene_toolkit.task.task_file import RobotStart, Task

SEED_OFFSET = 2_000_003  # Egg spots draw from their own random generator, made from the apartment's seed and this.
EGG_VOLUME = "eggs"  # The id prefix of the task's egg volumes.

Spot = tuple[str, str]  # A piece's id and the name of one of its slots.


def make_hunt_task(apartment: GeneratedApartment, start: RobotStart, catalog: PrefabCatalog, eggs: int = 3) -> Task:
    """Return a task with the robot's start and up to a number of egg volumes, each in a slot the robot can reach
    an egg in."""

    layout = apartment.layout
    rng = random.Random(apartment.seed + SEED_OFFSET)
    rooms = spot_rooms(apartment, catalog)
    pool = list(rooms)
    rng.shuffle(pool)

    floor = read_floor(layout, catalog)
    home = home_stretch(floor, apartment.rooms)
    chosen: list[Spot] = []
    while len(chosen) < eggs and pool:
        # Spread the eggs: a spot on a piece and in a room that has none yet comes first.
        pieces, used = {piece for piece, _ in chosen}, {rooms[spot] for spot in chosen}
        pool.sort(key=lambda spot: (spot[0] in pieces, rooms[spot] in used))
        spot = pool.pop(0)
        if spot[0] in pieces:
            continue
        trial = hunt_task(start, [*chosen, spot], apartment.seed)
        if eggs_reachable(layout, trial, catalog, floor, home):
            chosen.append(spot)

    return hunt_task(start, chosen, apartment.seed)


def spot_rooms(apartment: GeneratedApartment, catalog: PrefabCatalog) -> dict[Spot, str | None]:
    """Return every top and drawer with a prop volume, with the name of the room its piece stands in."""

    layout = apartment.layout
    poses = resolve_poses(layout, layout.objects, catalog)
    spots = {}
    for volume in layout.volumes:
        anchor = volume.anchor
        if (
            isinstance(anchor, ObjectAnchor)
            and anchor.slot
            and (anchor.slot == "top" or anchor.slot.startswith("drawer_"))
        ):
            pose = poses[anchor.object]
            room = next(
                (room.name for room in apartment.rooms if any(part.contains((pose.x, pose.y)) for part in room.parts)),
                None,
            )
            spots[(anchor.object, anchor.slot)] = room

    return spots


def hunt_task(start: RobotStart, spots: list[Spot], seed: int) -> Task:
    """Return the task with one egg volume in each spot."""

    volumes = [
        Volume(f"{EGG_VOLUME}{number}", ObjectAnchor(piece, 0.0, 0.0, 0.0, slot), None, {EGG_PREFAB: 1.0}, (1, 1))
        for number, (piece, slot) in enumerate(spots, start=1)
    ]

    return Task(start, [], volumes, seed)


def eggs_reachable(layout: Layout, task: Task, catalog: PrefabCatalog, floor: Floor, home: int) -> bool:
    """Fill the task the way a hunt does, and tell whether every egg fit and every egg on a top has the spot the
    robot parks at to reach it on the home floor."""

    filled = fill_volumes(layout, task, catalog)
    if any(volume.id in filled.left_out for volume in task.volumes):
        return False
    built = build_scene(filled.layout, catalog, filled.task.objects)
    distance = ARM_SIDE_REACH + STANCE_EXTENSION
    for egg in find_egg_targets(built, filled.task.objects):
        if egg.drawer:
            continue
        stance = (egg.position[0] - egg.approach[0] * distance, egg.position[1] - egg.approach[1] * distance)
        if not on_home(floor, home, stance):
            return False

    return True
