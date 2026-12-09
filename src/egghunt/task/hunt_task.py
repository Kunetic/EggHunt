"""Makes an egg hunt task for a generated, furnished apartment: where the robot starts, and volumes that hide eggs.

The eggs go in slots the furnishing gave volumes for props, which the robot's furniture check already found
reachable (see robot/furniture_access.py): tops and drawers, spread over the rooms where it can. Shelves are left
out for now, since the shelf above may be in the arm's way.
The hunt reaches for an egg on a top across the slot edge nearest to it (see egg_reach.py), which for a piece
against a wall may be its back. So the task is filled once, the way a hunt fills it, and every egg on a top must
have the spot the robot parks at to reach it on floor the robot can get to; an egg spot that fails is swapped for
another. An egg in a drawer needs no more: the check already made sure its drawer can be pulled open. But the arm
pulls a drawer out only so far in one stroke (DRAWER_PULL_REACH), less than a deep drawer, like a kitchen counter's,
can slide. So an egg in a drawer goes in its front part, which comes out far enough for the hand to come down on it,
and keeps clear of the drawer's walls, since the hand rolls to the egg and its fingers may come down toward any wall.
"""

import random

from egghunt.prefabs.egg import EGG_RADIUS
from egghunt.robot.door_access import Floor, read_floor
from egghunt.robot.furniture_access import home_stretch, on_home
from egghunt.robot.states.check_drawer import DRAWER_PULL_REACH, EGG_OUT, OPEN_SLACK
from egghunt.robot.states.targets import STANCE_EXTENSION
from egghunt.robot.stretch_geometry import ARM_SIDE_REACH
from egghunt.task.egg_reach import EGG_PREFAB, find_egg_targets
from scene_toolkit.generation.apartment_generator import GeneratedApartment
from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.layout.placed_objects import ObjectAnchor
from scene_toolkit.layout.volumes import Volume
from scene_toolkit.placement.poses import resolve_poses
from scene_toolkit.prefabs.builders.drawers import SLOT_BEHIND_FACE
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.scene.scene_builder import build_scene
from scene_toolkit.spawning.filling import fill_volumes
from scene_toolkit.task.task_file import RobotStart, Task

SEED_OFFSET = 2_000_003  # Egg spots draw from their own random generator, made from the apartment's seed and this.
EGG_VOLUME = "eggs"  # The id prefix of the task's egg volumes.
# Meters behind a drawer's face an egg's middle may lie, at most: pulled out as far as the arm pulls it, give or take
# the slack the hunt allows, the drawer brings it EGG_OUT out in front of the furniture.
DEEPEST_DRAWER_EGG = DRAWER_PULL_REACH - OPEN_SLACK - EGG_OUT
# Meters a drawer egg's volume keeps from the slot's walls: the hand rolls to close across the egg, whichever way it
# lies, so its fingertips, about 6.2 cm from the egg's middle, may come down beside it toward any wall. The egg keeps
# at least its half width, 2.5 cm, inside the volume on top of this.
FINGER_ROOM = 0.04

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
        trial = hunt_task(layout, catalog, start, [*chosen, spot], apartment.seed)
        if eggs_reachable(layout, trial, catalog, floor, home):
            chosen.append(spot)

    return hunt_task(layout, catalog, start, chosen, apartment.seed)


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


def hunt_task(layout: Layout, catalog: PrefabCatalog, start: RobotStart, spots: list[Spot], seed: int) -> Task:
    """Return the task with one egg volume in each spot: the whole slot for a top, and the front part of a drawer."""

    volumes = [egg_volume(f"{EGG_VOLUME}{number}", layout, catalog, spot) for number, spot in enumerate(spots, start=1)]

    return Task(start, [], volumes, seed)


def egg_volume(volume_id: str, layout: Layout, catalog: PrefabCatalog, spot: Spot) -> Volume:
    """Return a volume for one egg in a spot: the whole slot of a top, or the part of a drawer that comes out far
    enough for the hand, clear of the drawer's walls for the fingers."""

    piece, slot_name = spot
    if not slot_name.startswith("drawer_"):
        return Volume(volume_id, ObjectAnchor(piece, 0.0, 0.0, 0.0, slot_name), None, {EGG_PREFAB: 1.0}, (1, 1))

    host = next(item for item in layout.objects if item.id == piece)
    half_width, half_depth, half_height = catalog.describe(host.prefab, host.params).slots[slot_name].half_size
    # In the slot, the drawer pulls out along -y. Back from the slot's front edge, the egg's middle may lie as deep as
    # DEEPEST_DRAWER_EGG behind the drawer's face, with the egg's own half beyond that.
    front = -half_depth + FINGER_ROOM
    back = min(half_depth - FINGER_ROOM, -half_depth + DEEPEST_DRAWER_EGG + EGG_RADIUS - SLOT_BEHIND_FACE)
    anchor = ObjectAnchor(piece, 0.0, round((front + back) / 2, 4), 0.0, slot_name)
    size = (round(2 * (half_width - FINGER_ROOM), 4), round(back - front, 4), round(2 * half_height, 4))

    return Volume(volume_id, anchor, size, {EGG_PREFAB: 1.0}, (1, 1))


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
