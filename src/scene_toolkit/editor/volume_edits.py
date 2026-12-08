"""Edits the volumes the editor shows: the environment's volumes and those of the shown task.

Like objects, a volume lives either in the layout or in the task, and edits only change the active layer.
A volume is made by dragging a box on the floor, or by filling one of an object's slots.
It's moved and turned like an object, resized by dragging a corner, can be attached to another kind of thing,
and its rules are changed in the properties box. Reseeding picks a new seed for the active layer,
so its volumes spawn something new; it's an edit, so undo brings back the seed before.
Every function returns a new stage; the old one is left unchanged.
"""

import json
import math
import random
from dataclasses import replace

import numpy as np

from scene_toolkit.editor.editor_session import Document
from scene_toolkit.editor.object_edits import (
    LAYOUT_PART,
    TASK_PART,
    Stage,
    all_objects,
    in_slot,
    object_poses,
    used_item_ids,
)
from scene_toolkit.layout.item_edits import turned
from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.layout.placed_objects import (
    Anchor,
    CeilingAnchor,
    FloorAnchor,
    FreeAnchor,
    ObjectAnchor,
    PlacedObject,
    WallAnchor,
    anchor_to_dict,
)
from scene_toolkit.layout.property_edits import read_numbers
from scene_toolkit.layout.snapping import GRID_SIZE
from scene_toolkit.layout.volumes import Volume, check_volume, volume_to_dict
from scene_toolkit.placement.anchor_upkeep import reattach_wall_anchors
from scene_toolkit.placement.object_drops import snap_to_grid, surface_anchor, wall_anchor
from scene_toolkit.placement.poses import Pose, rotate
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.scene.wall_geometry import Box
from scene_toolkit.spawning.filling import fill_volumes
from scene_toolkit.spawning.spawner import volume_box

NEW_VOLUME_HEIGHT = 0.5  # Meters; how tall a volume dragged on the floor starts out.
NEW_VOLUME_COUNT = (1, 3)
SEED_RANGE = 2**31  # Seeds are picked from 0 up to this.

# The anchor fields a volume has, by the kind of thing it's attached to, like an object's.
ANCHOR_FIELDS = {
    FloorAnchor: {"x", "y", "rotation"},
    WallAnchor: {"along", "gap", "height"},
    CeilingAnchor: {"x", "y", "rotation", "gap"},
    FreeAnchor: {"x", "y", "z", "rotation"},
    ObjectAnchor: {"x", "y", "rotation"},
}
SIZE_FIELDS = ("width", "depth", "height")

# Which way each outline corner lies from the volume's middle, along its width and its depth.
CORNER_SIGNS = {0: (-1, -1), 1: (1, -1), 2: (1, 1), 3: (-1, 1)}


def volume_part(stage: Stage, volume_id: str) -> str | None:
    """Return whether a volume lives in the layout or the task, or None when there's no such volume."""

    if any(volume.id == volume_id for volume in stage.layout.volumes):
        return LAYOUT_PART
    if stage.task and any(volume.id == volume_id for volume in stage.task.volumes):
        return TASK_PART

    return None


def find_volume(stage: Stage, volume_id: str) -> Volume:
    """Return the volume with this id, or raise when there's none."""

    for volume in [*stage.layout.volumes, *(stage.task.volumes if stage.task else [])]:
        if volume.id == volume_id:
            return volume

    raise ValueError(f"Unknown volume {volume_id}")


def add_volume(
    stage: Stage, catalog: PrefabCatalog, corner: tuple[float, float], other_corner: tuple[float, float], part: str
) -> tuple[Stage, str]:
    """Add a volume standing on the floor between two corners on the grid, in the layout or the task.

    It starts out holding one to three of the first prefab; its id is returned too.
    """

    x1, y1, x2, y2 = (snap_to_grid(value) for value in (*corner, *other_corner))
    width, depth = abs(x2 - x1), abs(y2 - y1)
    if width < GRID_SIZE or depth < GRID_SIZE:
        raise ValueError("Drag out a volume at least one grid step wide and deep")

    anchor = FloorAnchor(round((x1 + x2) / 2, 6), round((y1 + y2) / 2, 6), 0)
    size = (round(width, 6), round(depth, 6), NEW_VOLUME_HEIGHT)

    return put_volume(stage, catalog, anchor, size, part)


def fill_slot(stage: Stage, catalog: PrefabCatalog, object_id: str, slot: str, part: str) -> tuple[Stage, str]:
    """Add a volume that takes the size of one of an object's slots, like a table's top; its id is returned too."""

    host = next((item for item in all_objects(stage) if item.id == object_id), None)
    if host is None:
        raise ValueError(f"Unknown object {object_id}")
    if part == LAYOUT_PART and host not in stage.layout.objects:
        raise ValueError("A volume in the environment can only fill the slots of the environment's objects")
    if slot not in catalog.describe(host.prefab, host.params).slots:
        raise ValueError(f"{object_id} has no slot named '{slot}'")

    return put_volume(stage, catalog, ObjectAnchor(object_id, 0.0, 0.0, 0, slot), None, part)


def put_volume(
    stage: Stage, catalog: PrefabCatalog, anchor: Anchor, size: tuple[float, float, float] | None, part: str
) -> tuple[Stage, str]:
    """Add a new volume with starting rules to the layout or the task, and return its id too."""

    if part == TASK_PART and stage.task is None:
        raise ValueError("Pick a task to add task volumes to")
    if not catalog.names():
        raise ValueError("There are no prefabs to fill a volume with")

    used_ids = used_item_ids(stage) | {volume.id for volume in all_volumes(stage)}
    number = 1
    while f"volume{number}" in used_ids:
        number += 1

    volume = Volume(f"volume{number}", anchor, size, {catalog.names()[0]: 1.0}, NEW_VOLUME_COUNT)
    return with_volumes(stage, part, [*part_volumes(stage, part), volume]), volume.id


def move_volume(stage: Stage, catalog: PrefabCatalog, volume_id: str, delta: tuple[float, float]) -> Stage:
    """Shift a volume by whole grid steps; one against a wall slides along it, one on an object moves on it."""

    volume = find_volume(stage, volume_id)
    if volume.fits_slot:
        raise ValueError(f"{volume_id} fills its slot, so it moves with its object")

    shift_x, shift_y = snap_to_grid(delta[0]), snap_to_grid(delta[1])
    anchor = volume.anchor
    if isinstance(anchor, WallAnchor):
        along_x, along_y = wall_direction(stage.layout, anchor.wall)
        anchor = replace(anchor, along=round(anchor.along + shift_x * along_x + shift_y * along_y, 6))
    elif isinstance(anchor, ObjectAnchor):
        host_yaw = object_poses(stage, catalog)[anchor.object].yaw
        local_x, local_y = rotate(shift_x, shift_y, -host_yaw)
        anchor = replace(anchor, x=round(anchor.x + local_x, 6), y=round(anchor.y + local_y, 6))
    else:
        anchor = replace(anchor, x=round(anchor.x + shift_x, 6), y=round(anchor.y + shift_y, 6))

    return replace_volume(stage, replace(volume, anchor=anchor))


def resize_volume(
    stage: Stage, catalog: PrefabCatalog, volume_id: str, corner: int, point: tuple[float, float]
) -> Stage:
    """Drag one corner of a volume's box to a point, keeping the opposite corner where it is.

    Corners are numbered like the outline the editor gets: 0 at the volume's own back left, then around.
    Width and depth snap to whole grid steps. A volume that filled its slot gets its own size.
    """

    volume = find_volume(stage, volume_id)
    box = volume_world_box(stage, catalog, volume)
    sign_x, sign_y = CORNER_SIGNS[corner]
    half_x, half_y, half_z = box.half_size

    # Work in the volume's own frame, from the corner that stays put.
    fixed = (-sign_x * half_x, -sign_y * half_y)
    local = rotate(point[0] - box.center[0], point[1] - box.center[1], -box.yaw)
    width = max(GRID_SIZE, snap_to_grid(abs(local[0] - fixed[0])))
    depth = max(GRID_SIZE, snap_to_grid(abs(local[1] - fixed[1])))
    middle = rotate(fixed[0] + sign_x * width / 2, fixed[1] + sign_y * depth / 2, box.yaw)
    center = (box.center[0] + middle[0], box.center[1] + middle[1])

    resized = replace(volume, size=(round(width, 6), round(depth, 6), round(2 * half_z, 6)))
    return replace_volume(stage, replace(resized, anchor=anchor_at(stage, catalog, resized, center)))


def anchor_at(stage: Stage, catalog: PrefabCatalog, volume: Volume, center: tuple[float, float]) -> Anchor:
    """Return the volume's anchor moved so the volume's middle is at a spot, keeping what it's attached to."""

    anchor = volume.anchor
    x, y = round(center[0], 6), round(center[1], 6)
    if isinstance(anchor, WallAnchor):
        wall = next(wall for wall in stage.layout.walls if wall.id == anchor.wall)
        start, _ = stage.layout.wall_ends(wall)
        along_x, along_y = wall_direction(stage.layout, wall.id)
        return replace(anchor, along=round((x - start.x) * along_x + (y - start.y) * along_y, 6))
    if not isinstance(anchor, ObjectAnchor):
        return replace(anchor, x=x, y=y)

    host = next(item for item in all_objects(stage) if item.id == anchor.object)
    pose = object_poses(stage, catalog)[host.id]
    if anchor.slot is None:
        local_x, local_y = rotate(x - pose.x, y - pose.y, -pose.yaw)
    else:
        slot = catalog.describe(host.prefab, host.params).slots[anchor.slot].placed((pose.x, pose.y, pose.z), pose.yaw)
        local_x, local_y = (slot.rotation.T @ (np.array([x, y, slot.center[2]]) - slot.center))[:2]

    return replace(anchor, x=round(float(local_x), 6), y=round(float(local_y), 6))


def rotate_volume(stage: Stage, volume_id: str, rotation: float) -> Stage:
    """Turn a volume to an angle in degrees; one against a wall always lies along it."""

    volume = find_volume(stage, volume_id)
    if isinstance(volume.anchor, WallAnchor):
        raise ValueError(f"{volume_id} lies against a wall, so it always runs along it")

    return replace_volume(stage, replace(volume, anchor=turned(volume.anchor, rotation)))


def set_volume_properties(stage: Stage, catalog: PrefabCatalog, volume_id: str, values: dict) -> Stage:
    """Change a volume's anchor fields, size, and rules.

    Anchor fields and width, depth and height are numbers; against a wall, the anchor's height is called bottom,
    so it doesn't clash with the volume's own height. Prefabs is JSON like {"egg": 1, "mug": 2},
    count is JSON like [1, 3], spacing (the room kept between objects) is a number, and random_turn
    is true or false. Gap is the anchor's gap, like the room between a wall and the volume's back.
    A size field on a volume that fills its slot gives it its own size, starting from the slot's.
    On an object, slot moves the volume into another of the object's slots, like a cabinet's drawer;
    one that fills its slot then fills the new one.
    """

    volume = find_volume(stage, volume_id)
    values = dict(values)
    slot = values.pop("slot", None)

    rules = {}
    if "prefabs" in values:
        rules["prefabs"] = read_prefabs(read_json(values.pop("prefabs"), "Prefabs"), catalog)
    if "count" in values:
        rules["count"] = read_count(read_json(values.pop("count"), "Count"))
    if "random_turn" in values:
        rules["random_turn"] = read_json(values.pop("random_turn"), "Random turn") is True
    if "spacing" in values:
        rules["gap"] = read_numbers("volume", {"spacing": values.pop("spacing")}, {"spacing"})["spacing"]

    sizes = {name: values.pop(name) for name in SIZE_FIELDS if name in values}
    if sizes:
        current = volume.size or slot_size(stage, catalog, volume)
        numbers = read_numbers("volume", sizes, set(SIZE_FIELDS))
        rules["size"] = tuple(numbers.get(name, value) for name, value in zip(SIZE_FIELDS, current, strict=True))

    if isinstance(volume.anchor, WallAnchor) and "bottom" in values:
        values["height"] = values.pop("bottom")
    anchor = replace(volume.anchor, **read_numbers("volume", values, ANCHOR_FIELDS[type(volume.anchor)]))
    if slot is not None:
        anchor = in_slot(stage, catalog, anchor, slot)
    changed = replace(volume, anchor=anchor, **rules)
    check_volume(changed)

    return replace_volume(stage, changed)


def set_volume_anchor(stage: Stage, catalog: PrefabCatalog, volume_id: str, kind: str) -> Stage:
    """Attach a volume to another kind of thing, keeping it as close to where it is as the kind allows.

    On the floor or the ceiling it keeps its spot and turn; free in the room it also keeps its height.
    Against a wall it goes against the nearest wall, at its height. On an object it goes in the top slot
    of the highest object under it. A volume that filled its slot keeps the slot's size.
    """

    volume = find_volume(stage, volume_id)
    box = volume_world_box(stage, catalog, volume)
    size = volume.size or slot_size(stage, catalog, volume)
    x, y = round(box.center[0], 6), round(box.center[1], 6)
    bottom = round(box.center[2] - box.half_size[2], 6)
    rotation = round(math.degrees(box.yaw)) % 360

    if kind == "floor":
        anchor = FloorAnchor(x, y, rotation)
    elif kind == "ceiling":
        anchor = CeilingAnchor(x, y, rotation)
    elif kind == "free":
        anchor = FreeAnchor(x, y, bottom, rotation)
    elif kind == "wall":
        anchor = wall_anchor(stage.layout, size[1] / 2, x, y, math.inf)
        if anchor is None:
            raise ValueError(f"There's no wall next to {volume_id} to put it against")
        anchor = replace(anchor, height=bottom)
    elif kind == "object":
        hosts = part_hosts(stage, volume_part(stage, volume_id))
        anchor = surface_anchor(catalog, hosts, object_poses(stage, catalog), x, y, box.yaw)
        if anchor is None:
            raise ValueError(f"There's nothing under {volume_id} to put it on")
    else:
        raise ValueError(f"A volume can be attached to floor, wall, ceiling, free or object, not to {kind}")

    return replace_volume(stage, replace(volume, anchor=anchor, size=size))


def delete_volume(stage: Stage, volume_id: str) -> Stage:
    """Delete a volume, and with it everything it spawned."""

    part = volume_part(stage, volume_id)
    if part is None:
        raise ValueError(f"Unknown volume {volume_id}")

    return with_volumes(stage, part, [volume for volume in part_volumes(stage, part) if volume.id != volume_id])


def reseed(stage: Stage, part: str) -> Stage:
    """Pick a new seed for the layout's volumes or the task's, so they spawn something new."""

    seed = random.randrange(SEED_RANGE)  # A seed for a scene, not for anything secret.
    if part == LAYOUT_PART:
        return replace(stage, layout=replace(stage.layout, seed=seed))
    if stage.task is None:
        raise ValueError("Pick a task to reseed its volumes")

    return replace(stage, task=replace(stage.task, seed=seed))


def keep_volume_anchors(before: Document, after: Document, catalog: PrefabCatalog) -> Document:
    """Return the edited document with every volume's anchor pointing at something real.

    Like objects, a volume against a wall follows a split or joined wall, and a volume whose wall or
    object is gone is put on the floor where it was, keeping its size.
    """

    def upkeep(volumes: list[Volume], known_ids: set[str], stage_before: Stage) -> list[Volume]:
        wall_ids = {wall.id for wall in after.layout.walls}
        kept = []
        for volume in reattach_wall_anchors(before.layout, after.layout, volumes):
            anchor = volume.anchor
            lost_wall = isinstance(anchor, WallAnchor) and anchor.wall not in wall_ids
            lost_host = isinstance(anchor, ObjectAnchor) and anchor.object not in known_ids
            if lost_wall or lost_host:
                volume = on_floor_where_it_was(stage_before, catalog, volume)
            kept.append(volume)
        return kept

    layout_ids = {item.id for item in after.layout.objects}
    layout_volumes = upkeep(after.layout.volumes, layout_ids, Stage(before.layout, None))
    tasks = {}
    for name, task in after.tasks.items():
        known_ids = layout_ids | {item.id for item in task.objects}
        stage_before = Stage(before.layout, before.tasks.get(name, task))
        tasks[name] = replace(task, volumes=upkeep(task.volumes, known_ids, stage_before))

    return Document(replace(after.layout, volumes=layout_volumes), tasks)


def on_floor_where_it_was(stage_before: Stage, catalog: PrefabCatalog, volume: Volume) -> Volume:
    """Return a volume put on the floor where it stood before an edit, keeping its size."""

    old = next((candidate for candidate in all_volumes(stage_before) if candidate.id == volume.id), volume)
    box = volume_world_box(stage_before, catalog, old)
    size = old.size or slot_size(stage_before, catalog, old)
    anchor = FloorAnchor(round(box.center[0], 6), round(box.center[1], 6), round(math.degrees(box.yaw)) % 360)

    return replace(volume, anchor=anchor, size=size)


def describe_volumes(stage: Stage, catalog: PrefabCatalog) -> dict:
    """Return what the editor draws and shows for the volumes and what they spawn.

    Each volume has its id, part (layout or task), anchor kind and fields, its size (None when it fills
    its slot) and the slot's size, its outline on the floor, its bottom and top, the spot it's tied to,
    its rules, and how many objects didn't fit. Spawned objects have their id, prefab, part, volume and outline.
    The seeds of the layout and the task are included.
    """

    filled = fill_volumes(stage.layout, stage.task, catalog)
    everything = [*filled.layout.objects, *(filled.task.objects if filled.task else [])]
    filled_stage = Stage(filled.layout, filled.task)
    poses = object_poses(filled_stage, catalog)

    volumes = []
    for volume in all_volumes(stage):
        box = volume_world_box(stage, catalog, volume)
        data = volume_to_dict(volume)
        volumes.append(
            {
                **data,
                "part": volume_part(stage, volume.id),
                "anchor_kind": anchor_kind(volume.anchor),
                "anchor": anchor_to_dict(volume.anchor),
                "size": list(volume.size) if volume.size else None,
                "slot_size": list(slot_size(stage, catalog, volume)) if volume.fits_slot else None,
                "outline": box_outline(box),
                "bottom": box.center[2] - box.half_size[2],
                "top": box.center[2] + box.half_size[2],
                "yaw": box.yaw,
                "tie": volume_tie(stage, volume, poses),
                "spacing": volume.gap,
                "left_out": filled.left_out.get(volume.id, 0),
            }
        )

    present = {item.id for item in all_objects(stage)}
    spawned = []
    for item in everything:
        if item.id in present:
            continue
        info = catalog.describe(item.prefab, item.params)
        spawned.append(
            {
                "id": item.id,
                "prefab": item.prefab,
                "part": LAYOUT_PART if item in filled.layout.objects else TASK_PART,
                "volume": item.id.rsplit("_", 1)[0],
                "outline": footprint_outline(info.footprint, poses[item.id]),
            }
        )

    seeds = {"layout": stage.layout.seed, "task": stage.task.seed if stage.task else None}
    return {"volumes": volumes, "spawned": spawned, "seeds": seeds}


def volume_world_box(stage: Stage, catalog: PrefabCatalog, volume: Volume) -> Box:
    """Return where a volume's box is in the world."""

    hosts = {item.id: item for item in all_objects(stage)}
    return volume_box(stage.layout, volume, catalog, hosts, object_poses(stage, catalog))


def slot_size(stage: Stage, catalog: PrefabCatalog, volume: Volume) -> tuple[float, float, float]:
    """Return the size of the slot a volume is in, as width, depth and height."""

    box = volume_world_box(stage, catalog, replace(volume, size=None))
    return tuple(round(2 * half, 6) for half in box.half_size)


def volume_tie(stage: Stage, volume: Volume, poses: dict[str, Pose]) -> tuple[float, float] | None:
    """Return the spot a volume is tied to on the top view: its wall at the anchor, or its object."""

    anchor = volume.anchor
    if isinstance(anchor, WallAnchor):
        wall = next(wall for wall in stage.layout.walls if wall.id == anchor.wall)
        start, _ = stage.layout.wall_ends(wall)
        along_x, along_y = wall_direction(stage.layout, wall.id)
        return (start.x + along_x * anchor.along, start.y + along_y * anchor.along)
    if isinstance(anchor, ObjectAnchor):
        host = poses[anchor.object]
        return (host.x, host.y)

    return None


def box_outline(box: Box) -> list[list[float]]:
    """Return a box's four corners on the floor, seen from above."""

    half_x, half_y = box.half_size[:2]
    corners = [(-half_x, -half_y), (half_x, -half_y), (half_x, half_y), (-half_x, half_y)]
    return [
        [round(box.center[0] + x, 6), round(box.center[1] + y, 6)] for x, y in (rotate(*c, box.yaw) for c in corners)
    ]


def footprint_outline(footprint: tuple[float, float, float, float], pose: Pose) -> list[list[float]]:
    """Return an object's footprint's four corners on the floor, where the object stands."""

    min_x, max_x, min_y, max_y = footprint
    corners = [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)]
    return [[round(pose.x + x, 6), round(pose.y + y, 6)] for x, y in (rotate(*c, pose.yaw) for c in corners)]


def anchor_kind(anchor: Anchor) -> str:
    """Return what a volume is attached to: "floor", "wall", "ceiling", "free" or "object"."""

    kinds = {FloorAnchor: "floor", WallAnchor: "wall", CeilingAnchor: "ceiling", FreeAnchor: "free"}
    return kinds.get(type(anchor), "object")


def read_json(text: str, label: str):
    """Read a value written as JSON, or raise a ValueError naming the field."""

    try:
        return json.loads(text) if isinstance(text, str) else text
    except json.JSONDecodeError:
        raise ValueError(f"{label} isn't valid JSON") from None


def read_prefabs(value, catalog: PrefabCatalog) -> dict[str, float]:
    """Check prefab chances like {"egg": 1, "mug": 2}: known prefabs, each with a chance above 0."""

    if not isinstance(value, dict) or not value:
        raise ValueError('Prefabs needs a prefab name and chance for each, like {"egg": 1, "mug": 2}')
    unknown = sorted(set(value) - set(catalog.names()))
    if unknown:
        raise ValueError(f"Unknown prefabs: {', '.join(unknown)}")
    if not all(isinstance(chance, (int, float)) and chance > 0 for chance in value.values()):
        raise ValueError("Each prefab's chance must be a number above 0")

    return {name: float(chance) for name, chance in value.items()}


def read_count(value) -> tuple[int, int]:
    """Check a count like [1, 3]: the fewest and the most objects, whole numbers."""

    if not (isinstance(value, list) and len(value) == 2 and all(isinstance(number, int) for number in value)):
        raise ValueError("Count needs the fewest and the most objects, like [1, 3]")

    return (value[0], value[1])


def wall_direction(layout: Layout, wall_id: str) -> tuple[float, float]:
    """Return the one-meter direction from a wall's start node to its end node."""

    wall = next(wall for wall in layout.walls if wall.id == wall_id)
    start, end = layout.wall_ends(wall)
    length = layout.wall_length(wall)

    return (end.x - start.x) / length, (end.y - start.y) / length


def all_volumes(stage: Stage) -> list[Volume]:
    """Return the layout's volumes followed by the task's."""

    return [*stage.layout.volumes, *(stage.task.volumes if stage.task else [])]


def part_volumes(stage: Stage, part: str) -> list[Volume]:
    """Return the volumes in the layout or in the task."""

    return list(stage.layout.volumes) if part == LAYOUT_PART else list(stage.task.volumes)


def part_hosts(stage: Stage, part: str) -> list[PlacedObject]:
    """Return the objects a volume in this part may sit on."""

    return list(stage.layout.objects) if part == LAYOUT_PART else all_objects(stage)


def with_volumes(stage: Stage, part: str, volumes: list[Volume]) -> Stage:
    """Return a stage with the layout's or the task's volumes swapped."""

    if part == LAYOUT_PART:
        return replace(stage, layout=replace(stage.layout, volumes=volumes))

    return replace(stage, task=replace(stage.task, volumes=volumes))


def replace_volume(stage: Stage, changed: Volume) -> Stage:
    """Return a stage where a volume is swapped for its changed version, in the part it lives in."""

    part = volume_part(stage, changed.id)
    volumes = [changed if volume.id == changed.id else volume for volume in part_volumes(stage, part)]

    return with_volumes(stage, part, volumes)
