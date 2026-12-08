"""Edits the objects the editor shows: the environment's objects and those of the shown task.

The edits work on a stage: the environment's layout with the shown task, or with none.
An object lives either in the layout (furniture, part of the apartment) or in the task (like eggs).
Layout objects may only rest on other layout objects; task objects may rest on either.
After any edit, anchors are kept pointing at something real: an object against a wall that was
split follows the new wall, and an object whose wall or host was deleted stays where it was, on the floor.
Every function returns a new stage or document; the old one is left unchanged.
"""

from dataclasses import dataclass, replace

from scene_toolkit.editor.editor_session import Document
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
from scene_toolkit.placement.anchor_upkeep import reattach_wall_anchors, release_orphans
from scene_toolkit.placement.object_drops import anchor_of_kind, moved_object, new_object
from scene_toolkit.placement.poses import Pose, resolve_poses, rotate
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.task.task_file import Task

LAYOUT_PART = "layout"
TASK_PART = "task"

# What each kind of anchor is called in the editor, and which of its fields the properties box can change.
ANCHOR_KINDS = {
    FloorAnchor: ("floor", {"x", "y", "rotation"}),
    WallAnchor: ("wall", {"along", "gap", "height"}),
    CeilingAnchor: ("ceiling", {"x", "y", "rotation", "gap"}),
    FreeAnchor: ("free", {"x", "y", "z", "rotation"}),
    ObjectAnchor: ("object", {"x", "y", "rotation"}),
}


@dataclass(frozen=True)
class Stage:
    """The environment's layout with the shown task, or with none: what the top view shows and edits."""

    layout: Layout
    task: Task | None


def stage_of(document: Document, task_name: str | None) -> Stage:
    """Return the stage for a document with one of its tasks shown, or none."""

    return Stage(document.layout, document.tasks[task_name] if task_name else None)


def with_stage(document: Document, task_name: str | None, stage: Stage) -> Document:
    """Return a document with an edited stage put back: its layout, and its task under the task's name."""

    document = replace(document, layout=stage.layout)

    return document.with_task(task_name, stage.task) if task_name else document


def all_objects(stage: Stage) -> list[PlacedObject]:
    """Return the layout's objects followed by the task's."""

    return [*stage.layout.objects, *(stage.task.objects if stage.task else [])]


def object_poses(stage: Stage, catalog: PrefabCatalog) -> dict[str, Pose]:
    """Return where every object stands, by id."""

    return resolve_poses(stage.layout, all_objects(stage), catalog)


def object_part(stage: Stage, object_id: str) -> str | None:
    """Return whether an object lives in the layout or the task, or None when there's no such object."""

    if any(item.id == object_id for item in stage.layout.objects):
        return LAYOUT_PART
    if stage.task and any(item.id == object_id for item in stage.task.objects):
        return TASK_PART

    return None


def find_object(stage: Stage, object_id: str) -> PlacedObject:
    """Return the object with this id, or raise when there's none."""

    for item in all_objects(stage):
        if item.id == object_id:
            return item

    raise ValueError(f"Unknown object {object_id}")


def hosts_for(stage: Stage, part: str) -> list[PlacedObject]:
    """Return the objects an object in this part may rest on."""

    return list(stage.layout.objects) if part == LAYOUT_PART else all_objects(stage)


def add_object(
    stage: Stage, catalog: PrefabCatalog, prefab: str, point: tuple[float, float], snap_radius: float, part: str
) -> tuple[Stage, str]:
    """Put down a new object of a prefab at a point, in the layout or the task; return its id too."""

    if part == TASK_PART and stage.task is None:
        raise ValueError("Pick a task to add task objects to")
    if part not in (LAYOUT_PART, TASK_PART):
        raise ValueError(f"Objects go in the layout or the task, not in {part}")
    if prefab not in catalog.names():
        raise ValueError(f"Unknown prefab {prefab}")

    used_ids = used_item_ids(stage)
    poses = object_poses(stage, catalog)
    item = new_object(stage.layout, catalog, hosts_for(stage, part), poses, prefab, point, snap_radius, used_ids)

    if part == LAYOUT_PART:
        stage = replace(stage, layout=replace(stage.layout, objects=[*stage.layout.objects, item]))
    else:
        stage = replace(stage, task=replace(stage.task, objects=[*stage.task.objects, item]))

    return stage, item.id


def move_object(
    stage: Stage, catalog: PrefabCatalog, object_id: str, delta: tuple[float, float], snap_radius: float
) -> Stage:
    """Drag an object by a distance; it lands on whatever it's dropped on (see object_drops)."""

    item = find_object(stage, object_id)
    hosts = hosts_for(stage, object_part(stage, object_id))
    moved = moved_object(stage.layout, catalog, item, hosts, object_poses(stage, catalog), delta, snap_radius)

    return replace_object(stage, moved)


def rotate_object(stage: Stage, object_id: str, rotation: float) -> Stage:
    """Turn an object to an angle in degrees; one against a wall always faces away from it."""

    item = find_object(stage, object_id)
    if isinstance(item.anchor, WallAnchor):
        raise ValueError(f"{object_id} stands against a wall and always faces away from it")

    return replace_object(stage, replace(item, anchor=turned(item.anchor, rotation)))


def set_object_properties(stage: Stage, catalog: PrefabCatalog, object_id: str, values: dict) -> Stage:
    """Change an object's anchor fields, the slot it's in when it rests on an object, and its prefab settings
    under the "params" key.

    Settings may only be ones the prefab has, and must build: a cabinet with -1 drawers is refused.
    """

    item = find_object(stage, object_id)
    values = dict(values)
    params = values.pop("params", {})
    slot = values.pop("slot", None)

    numbers = read_numbers("object", values, ANCHOR_KINDS[type(item.anchor)][1])
    anchor = replace(item.anchor, **numbers)
    if slot is not None:
        anchor = in_slot(stage, catalog, anchor, slot)

    known = catalog.default_params(item.prefab)
    unknown = set(params) - set(known)
    if unknown:
        raise ValueError(f"A {item.prefab} has no setting {', '.join(sorted(unknown))}")
    new_params = {**item.params, **params}
    check_params(catalog, item.prefab, new_params)

    return replace_object(stage, replace(item, anchor=anchor, params=new_params))


def set_object_anchor(stage: Stage, catalog: PrefabCatalog, object_id: str, kind: str) -> Stage:
    """Attach an object to another kind of thing: the floor, a wall, the ceiling, an object, or nothing (free).

    It stays as close to where it is as the new kind allows (see object_drops.anchor_of_kind).
    """

    item = find_object(stage, object_id)
    hosts = hosts_for(stage, object_part(stage, object_id))
    anchor = anchor_of_kind(stage.layout, catalog, item, hosts, object_poses(stage, catalog), kind)

    return replace_object(stage, replace(item, anchor=anchor))


def in_slot(stage: Stage, catalog: PrefabCatalog, anchor: Anchor, slot: str) -> ObjectAnchor:
    """Return an anchor moved into another slot of the object it rests on, in the slot's middle, keeping its turn."""

    if not isinstance(anchor, ObjectAnchor):
        raise ValueError("Only something resting on an object can go in one of its slots")
    if slot == anchor.slot:
        return anchor

    host = find_object(stage, anchor.object)
    slots = catalog.describe(host.prefab, host.params).slots
    if slot not in slots:
        raise ValueError(f"{host.id} has no slot {slot}; it has {', '.join(sorted(slots)) or 'none'}")

    return replace(anchor, slot=slot, x=0.0, y=0.0)


def check_params(catalog: PrefabCatalog, prefab: str, params: dict) -> None:
    """Raise a ValueError when a prefab can't be built with these settings."""

    try:
        catalog.describe(prefab, params)
    except Exception as error:  # A builder can fail in any way on a setting it doesn't expect.
        raise ValueError(f"A {prefab} can't be built with these settings: {error}") from None


def delete_object(stage: Stage, object_id: str) -> Stage:
    """Delete a layout or task object; whatever rested on it stays where it was, on the floor."""

    part = object_part(stage, object_id)
    if part is None:
        raise ValueError(f"Unknown object {object_id}")

    if part == LAYOUT_PART:
        objects = [item for item in stage.layout.objects if item.id != object_id]
        return replace(stage, layout=replace(stage.layout, objects=objects))

    objects = [item for item in stage.task.objects if item.id != object_id]
    return replace(stage, task=replace(stage.task, objects=objects))


def replace_object(stage: Stage, changed: PlacedObject) -> Stage:
    """Return a stage where an object is swapped for its changed version, in the part it lives in."""

    def swap(objects: list[PlacedObject]) -> list[PlacedObject]:
        return [changed if item.id == changed.id else item for item in objects]

    if object_part(stage, changed.id) == LAYOUT_PART:
        return replace(stage, layout=replace(stage.layout, objects=swap(stage.layout.objects)))

    return replace(stage, task=replace(stage.task, objects=swap(stage.task.objects)))


def keep_anchors(before: Document, after: Document, catalog: PrefabCatalog) -> Document:
    """Return the edited document with every anchor, in the environment and in every task, pointing at something real.

    Wall anchors follow a split or joined wall; anchors to deleted walls or objects become floor anchors
    where the object stood before the edit.
    """

    def upkeep(objects: list[PlacedObject], known_ids: set[str], stage_before: Stage) -> list[PlacedObject]:
        reattached = reattach_wall_anchors(before.layout, after.layout, objects)
        orphaned = any(not anchor_exists(item, after.layout, known_ids) for item in reattached)
        poses_before = object_poses(stage_before, catalog) if orphaned else {}
        return release_orphans(after.layout, reattached, known_ids, poses_before)

    layout_ids = {item.id for item in after.layout.objects}
    layout_objects = upkeep(after.layout.objects, layout_ids, Stage(before.layout, None))
    tasks = {}
    for name, task in after.tasks.items():
        known_ids = layout_ids | {item.id for item in task.objects}
        task_before = before.tasks.get(name, task)
        tasks[name] = replace(task, objects=upkeep(task.objects, known_ids, Stage(before.layout, task_before)))

    return Document(replace(after.layout, objects=layout_objects), tasks)


def anchor_exists(item: PlacedObject, layout: Layout, known_ids: set[str]) -> bool:
    """Tell whether the wall or object an object is anchored to is still there."""

    if isinstance(item.anchor, WallAnchor):
        return any(wall.id == item.anchor.wall for wall in layout.walls)
    if isinstance(item.anchor, ObjectAnchor):
        return item.anchor.object in known_ids

    return True


def used_item_ids(stage: Stage) -> set[str]:
    """Return every id in use in the layout and the task."""

    layout = stage.layout
    ids = {*layout.nodes, *(item.id for item in [*layout.walls, *layout.openings])}

    return ids | {item.id for item in all_objects(stage)}


def anchor_target(stage: Stage, item: PlacedObject, poses: dict[str, Pose]) -> tuple[float, float] | None:
    """Return the spot an object is tied to on the top view: its wall at the anchor, or its host; None on the floor."""

    anchor = item.anchor
    if isinstance(anchor, WallAnchor):
        wall = next(wall for wall in stage.layout.walls if wall.id == anchor.wall)
        start, end = stage.layout.wall_ends(wall)
        fraction = anchor.along / stage.layout.wall_length(wall)
        return (start.x + (end.x - start.x) * fraction, start.y + (end.y - start.y) * fraction)
    if isinstance(anchor, ObjectAnchor):
        host = poses[anchor.object]
        return (host.x, host.y)

    return None


def describe_objects(stage: Stage, catalog: PrefabCatalog) -> list[dict]:
    """Return what the editor draws and shows for each object, in the order of all_objects.

    Each has its id, prefab, part (layout or task), anchor kind and fields, pose, its outline on the floor
    as four corners, the spot it's tied to (or None), its settings with their defaults filled in,
    and the names of its slots, which volumes can fill.
    """

    poses = object_poses(stage, catalog)
    described = []
    for item in all_objects(stage):
        pose = poses[item.id]
        info = catalog.describe(item.prefab, item.params)
        min_x, max_x, min_y, max_y = info.footprint
        corners = [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)]
        outline = []
        for corner_x, corner_y in corners:
            offset_x, offset_y = rotate(corner_x, corner_y, pose.yaw)
            outline.append([round(pose.x + offset_x, 6), round(pose.y + offset_y, 6)])

        described.append(
            {
                "id": item.id,
                "prefab": item.prefab,
                "part": object_part(stage, item.id),
                "anchor_kind": anchor_kind(item),
                "anchor": anchor_to_dict(item.anchor),
                "pose": {"x": pose.x, "y": pose.y, "z": pose.z, "yaw": pose.yaw},
                "height": info.height,
                "outline": outline,
                "tie": anchor_target(stage, item, poses),
                "params": {**catalog.default_params(item.prefab), **item.params},
                "slots": sorted(info.slots),
            }
        )

    return described


def anchor_kind(item: PlacedObject) -> str:
    """Return what an object is attached to: "floor", "wall", "ceiling", "free" or "object"."""

    return ANCHOR_KINDS[type(item.anchor)][0]
