"""Fills volumes with objects, picked and placed by chance, the same way every time for the same seed.

For each volume, the spawner picks how many objects go in, within the volume's count, then for each one
picks a prefab by the volume's chances and tries random spots until it finds one where the object fits:
- inside the volume's box, with every part of the object;
- clear of walls, and of every other object by the volume's gap. Objects are checked part by part,
  so an egg can go under a table, but not into one of its legs.
Objects that find no spot are left out, and counted, so the caller can tell how many didn't fit.

Spawned objects get ordinary anchors to whatever the volume is attached to, so they're placed, built
and kept like objects from a file: in a volume on the floor they stand on the floor; in an object's slot they
stand in that slot; against a wall they hang on the wall; on the ceiling they hang from it; and in a free
volume they're free too, standing on its bottom until the simulation lets them fall.
Each volume draws its own random numbers from the seed and its id, so adding or changing one volume
leaves what the others spawn alone.
"""

import math
import zlib
from dataclasses import dataclass

import numpy as np

from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.layout.placed_objects import (
    Anchor,
    CeilingAnchor,
    FloorAnchor,
    FreeAnchor,
    ObjectAnchor,
    PlacedObject,
    WallAnchor,
)
from scene_toolkit.layout.volumes import Volume
from scene_toolkit.placement.poses import Pose, anchored_pose, pose_against_wall, pose_on_object, resolve_poses, rotate
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.prefabs.slots import Slot
from scene_toolkit.scene.wall_geometry import Box, Gap, calculate_wall_boxes
from scene_toolkit.spawning.boxes import boxes_overlap, inside_box, placed_box

TRIES = 60  # Random spots tried for each object before it's left out.
SLACK = 1e-3  # Meters an object may stick out of its volume, for rounding.


@dataclass(frozen=True)
class SpawnResult:
    """The objects spawned in some volumes, and how many objects didn't fit, by volume id."""

    objects: list[PlacedObject]
    left_out: dict[str, int]


def spawn(
    layout: Layout, volumes: list[Volume], objects: list[PlacedObject], catalog: PrefabCatalog, seed: int
) -> SpawnResult:
    """Fill volumes with objects, in order, keeping clear of the walls, the objects given and each other.

    objects are everything already placed, like the layout's objects and a task's; volumes may sit on them.
    """

    hosts = {item.id: item for item in objects}
    poses = resolve_poses(layout, objects, catalog)
    walls = wall_boxes(layout)
    taken = [
        placed_box(part, poses[item.id])
        for item in objects
        for part in catalog.describe(item.prefab, item.params).parts
    ]
    used_ids = {*hosts, *(volume.id for volume in volumes)}

    spawned: list[PlacedObject] = []
    left_out: dict[str, int] = {}
    for volume in volumes:
        missing_prefabs = sorted(set(volume.prefabs) - set(catalog.names()))
        if missing_prefabs:
            raise ValueError(f"Volume {volume.id} uses unknown prefabs: {', '.join(missing_prefabs)}")

        rng = np.random.default_rng([seed, zlib.crc32(volume.id.encode())])
        box = volume_box(layout, volume, catalog, hosts, poses)
        names = list(volume.prefabs)
        chances = np.array([volume.prefabs[name] for name in names], dtype=float)
        count = int(rng.integers(volume.count[0], volume.count[1] + 1))

        for _ in range(count):
            prefab = str(rng.choice(names, p=chances / chances.sum()))
            item_id = fresh_id(volume.id, used_ids)
            found = find_spot(layout, catalog, volume, box, prefab, item_id, rng, hosts, poses, walls, taken)
            if found is None:
                left_out[volume.id] = left_out.get(volume.id, 0) + 1
                continue

            item, pose, parts = found
            used_ids.add(item.id)
            poses[item.id] = pose
            taken.extend(parts)
            spawned.append(item)

    return SpawnResult(spawned, left_out)


def find_spot(
    layout: Layout,
    catalog: PrefabCatalog,
    volume: Volume,
    box: Box,
    prefab: str,
    item_id: str,
    rng: np.random.Generator,
    hosts: dict[str, PlacedObject],
    poses: dict[str, Pose],
    walls: list[Box],
    taken: list[Box],
) -> tuple[PlacedObject, Pose, list[Box]] | None:
    """Try random spots in a volume for one object; return it with its pose and parts, or None when none fit."""

    parts_here = catalog.describe(prefab).parts
    for _ in range(TRIES):
        anchor = random_anchor(volume, box, rng, catalog, hosts, poses)
        item = PlacedObject(item_id, prefab, anchor)
        pose = anchored_pose(layout, item, catalog, hosts, poses.__getitem__)
        parts = [placed_box(part, pose) for part in parts_here]

        fits = all(inside_box(part, box, SLACK) for part in parts)
        clear = not any(boxes_overlap(part, other, volume.gap) for part in parts for other in taken)
        off_walls = not any(boxes_overlap(part, wall) for part in parts for wall in walls)
        if fits and clear and off_walls:
            return item, pose, parts

    return None


def volume_box(
    layout: Layout, volume: Volume, catalog: PrefabCatalog, hosts: dict[str, PlacedObject], poses: dict[str, Pose]
) -> Box:
    """Return where a volume's box is in the world."""

    anchor = volume.anchor
    if volume.size is None:
        host = hosts[anchor.object]
        slot = host_slot(catalog, host, poses[host.id], anchor.slot)
        return Box(tuple(slot.center), tuple(slot.half_size), slot_yaw(slot))

    width, depth, height = volume.size
    if isinstance(anchor, WallAnchor):
        pose = pose_against_wall(layout, anchor, (-width / 2, width / 2, -depth / 2, depth / 2))
    elif isinstance(anchor, CeilingAnchor):
        pose = Pose(anchor.x, anchor.y, layout.ceiling_height - anchor.gap - height, math.radians(anchor.rotation))
    elif isinstance(anchor, FreeAnchor):
        pose = Pose(anchor.x, anchor.y, anchor.z, math.radians(anchor.rotation))
    elif isinstance(anchor, FloorAnchor):
        pose = Pose(anchor.x, anchor.y, 0.0, math.radians(anchor.rotation))
    else:
        host = hosts[anchor.object]
        pose = pose_on_object(anchor, poses[host.id], host, catalog)

    return Box((pose.x, pose.y, pose.z + height / 2), (width / 2, depth / 2, height / 2), pose.yaw)


def random_anchor(
    volume: Volume,
    box: Box,
    rng: np.random.Generator,
    catalog: PrefabCatalog,
    hosts: dict[str, PlacedObject],
    poses: dict[str, Pose],
) -> Anchor:
    """Return an anchor for an object at a random spot in a volume, of the kind the volume's anchor asks for."""

    anchor = volume.anchor
    half_x, half_y, half_z = box.half_size
    bottom = box.center[2] - half_z
    turn = int(rng.integers(0, 360)) if volume.random_turn else 0
    rotation = (round(math.degrees(box.yaw)) + turn) % 360

    if isinstance(anchor, WallAnchor):
        along = anchor.along + rng.uniform(-half_x, half_x)
        height = bottom + rng.uniform(0.0, 2 * half_z)
        return WallAnchor(anchor.wall, anchor.side, round(along, 4), anchor.gap, round(height, 4))

    offset_x, offset_y = rotate(rng.uniform(-half_x, half_x), rng.uniform(-half_y, half_y), box.yaw)
    x, y = round(box.center[0] + offset_x, 4), round(box.center[1] + offset_y, 4)

    if isinstance(anchor, CeilingAnchor):
        return CeilingAnchor(x, y, rotation, anchor.gap)
    if isinstance(anchor, FreeAnchor):
        return FreeAnchor(x, y, round(bottom, 4), rotation)
    if isinstance(anchor, FloorAnchor):
        return FloorAnchor(x, y, rotation)

    # On an object: measured in its slot, or from its origin.
    host = hosts[anchor.object]
    host_pose = poses[host.id]
    if anchor.slot is None:
        local_x, local_y = rotate(x - host_pose.x, y - host_pose.y, -host_pose.yaw)
        turn_on_host = (rotation - round(math.degrees(host_pose.yaw))) % 360
        return ObjectAnchor(host.id, round(local_x, 4), round(local_y, 4), turn_on_host)

    slot = host_slot(catalog, host, host_pose, anchor.slot)
    local = slot.rotation.T @ (np.array([x, y, slot.center[2]]) - slot.center)
    turn_in_slot = (rotation - round(math.degrees(slot_yaw(slot)))) % 360
    return ObjectAnchor(host.id, round(float(local[0]), 4), round(float(local[1]), 4), turn_in_slot, anchor.slot)


def host_slot(catalog: PrefabCatalog, host: PlacedObject, pose: Pose, name: str) -> Slot:
    """Return one of an object's slots, where it is in the world."""

    slots = catalog.describe(host.prefab, host.params).slots
    if name not in slots:
        raise ValueError(f"{host.id} has no slot named '{name}'")

    return slots[name].placed((pose.x, pose.y, pose.z), pose.yaw)


def slot_yaw(slot: Slot) -> float:
    """Return how far a slot is turned around the vertical axis, in radians."""

    return math.atan2(slot.rotation[1, 0], slot.rotation[0, 0])


def wall_boxes(layout: Layout) -> list[Box]:
    """Return the solid boxes of every wall, with gaps where its doors and windows are."""

    boxes = []
    for wall in layout.walls:
        start, end = layout.wall_ends(wall)
        gaps = [
            Gap(opening.offset, opening.offset + opening.width, opening.sill, opening.sill + opening.height)
            for opening in layout.openings_in(wall)
        ]
        boxes += calculate_wall_boxes((start.x, start.y), (end.x, end.y), wall.thickness, wall.height, gaps)

    return boxes


def fresh_id(volume_id: str, used_ids: set[str]) -> str:
    """Return the first unused id made of a volume's id and a number, like "eggs_3"."""

    number = 1
    while f"{volume_id}_{number}" in used_ids:
        number += 1

    return f"{volume_id}_{number}"
