"""Decides what an object is anchored to when it's put down somewhere, like at the end of a drag in the editor.

The rules:
- something that moves freely, like a mug, lands in the top slot of a host it's dropped over;
- fixed furniture whose back comes close to a wall's face snaps against that wall;
- anything else stands on the floor;
- an object hung from the ceiling or floating free stays that way when it's moved.
An object can also be attached to a chosen kind of thing on purpose, like the ceiling (see anchor_of_kind).
Positions follow the editor's grid: a move shifts by whole grid steps, and a new object starts on the grid.
"""

import math
from dataclasses import replace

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
from scene_toolkit.layout.snapping import GRID_SIZE, project_onto_segment
from scene_toolkit.placement.poses import Pose
from scene_toolkit.prefabs.prefab_info import PrefabCatalog

SURFACE_SLOT = "top"  # The slot things land in when they're dropped onto a host.
ANCHOR_KINDS = ("floor", "wall", "ceiling", "free", "object")  # What an object can be attached to.


def new_object(
    layout: Layout,
    catalog: PrefabCatalog,
    hosts: list[PlacedObject],
    poses: dict[str, Pose],
    prefab: str,
    point: tuple[float, float],
    snap_radius: float,
    used_ids: set[str],
) -> PlacedObject:
    """Return a new object of a prefab, put down at a point on the grid, with a fresh id like "cabinet2"."""

    number = 1
    while f"{prefab}{number}" in used_ids:
        number += 1

    item = PlacedObject(f"{prefab}{number}", prefab, FloorAnchor(0.0, 0.0, 0.0))
    x, y = snap_to_grid(point[0]), snap_to_grid(point[1])
    anchor = drop_anchor(layout, catalog, item, hosts, poses, x, y, 0.0, snap_radius)

    return PlacedObject(item.id, prefab, anchor)


def moved_object(
    layout: Layout,
    catalog: PrefabCatalog,
    item: PlacedObject,
    hosts: list[PlacedObject],
    poses: dict[str, Pose],
    delta: tuple[float, float],
    snap_radius: float,
) -> PlacedObject:
    """Return an object shifted by whole grid steps, anchored to whatever it's dropped on."""

    pose = poses[item.id]
    x, y = pose.x + snap_to_grid(delta[0]), pose.y + snap_to_grid(delta[1])
    if isinstance(item.anchor, (CeilingAnchor, FreeAnchor)):
        return replace(item, anchor=replace(item.anchor, x=round(x, 6), y=round(y, 6)))

    anchor = drop_anchor(layout, catalog, item, hosts, poses, x, y, pose.yaw, snap_radius)
    if isinstance(anchor, WallAnchor) and isinstance(item.anchor, WallAnchor):
        anchor = replace(anchor, height=item.anchor.height)  # Something hung on a wall stays at its height.

    return PlacedObject(item.id, item.prefab, anchor, item.params)


def anchor_of_kind(
    layout: Layout,
    catalog: PrefabCatalog,
    item: PlacedObject,
    hosts: list[PlacedObject],
    poses: dict[str, Pose],
    kind: str,
) -> Anchor:
    """Return an anchor of a chosen kind for an object, keeping it as close to where it is as the kind allows.

    On the floor or the ceiling it keeps its spot and turn; free in the room it also keeps its height.
    Against a wall it goes against the nearest wall, at its height. On an object it lands in the top slot
    of the highest host under it. A kind that can't be used there raises a ValueError.
    """

    pose = poses[item.id]
    rotation = round(math.degrees(pose.yaw)) % 360
    x, y = round(pose.x, 6), round(pose.y, 6)

    if kind == "floor":
        return FloorAnchor(x, y, rotation)
    if kind == "ceiling":
        return CeilingAnchor(x, y, rotation)
    if kind == "free":
        return FreeAnchor(x, y, round(pose.z, 6), rotation)
    if kind == "wall":
        back = catalog.describe(item.prefab, item.params).footprint[3]
        anchor = wall_anchor(layout, back, pose.x, pose.y, math.inf)
        if anchor is None:
            raise ValueError(f"There's no wall next to {item.id} to put it against")
        return replace(anchor, height=round(pose.z, 6))
    if kind == "object":
        allowed = [host for host in hosts if host.id not in resting_on(item.id, hosts)]
        anchor = surface_anchor(catalog, allowed, poses, pose.x, pose.y, pose.yaw)
        if anchor is None:
            raise ValueError(f"There's nothing under {item.id} to put it on")
        return anchor

    raise ValueError(f"An object can be attached to {', '.join(ANCHOR_KINDS)}, not to {kind}")


def drop_anchor(
    layout: Layout,
    catalog: PrefabCatalog,
    item: PlacedObject,
    hosts: list[PlacedObject],
    poses: dict[str, Pose],
    x: float,
    y: float,
    yaw: float,
    snap_radius: float,
) -> Anchor:
    """Return the anchor for an object put down with its origin at a spot, turned by a yaw in radians.

    hosts are the objects it may land on; objects that rest on it are left out, so nothing ends up in a circle.
    """

    info = catalog.describe(item.prefab, item.params)
    if info.movable:
        allowed = [host for host in hosts if host.id not in resting_on(item.id, hosts)]
        anchor = surface_anchor(catalog, allowed, poses, x, y, yaw)
    else:
        anchor = wall_anchor(layout, info.footprint[3], x, y, snap_radius)

    return anchor or FloorAnchor(round(x, 6), round(y, 6), round(math.degrees(yaw)) % 360)


def surface_anchor(
    catalog: PrefabCatalog, hosts: list[PlacedObject], poses: dict[str, Pose], x: float, y: float, yaw: float
) -> ObjectAnchor | None:
    """Return an anchor in the top slot of the highest host under a spot, or None when there's none."""

    best: tuple[float, ObjectAnchor] | None = None
    for host in hosts:
        slots = catalog.describe(host.prefab, host.params).slots
        if SURFACE_SLOT not in slots or host.id not in poses:
            continue

        # Measure the spot in the slot's own frame, and skip slots it isn't over.
        pose = poses[host.id]
        slot = slots[SURFACE_SLOT].placed((pose.x, pose.y, pose.z), pose.yaw)
        local = slot.rotation.T @ (np.array([x, y, slot.center[2]]) - slot.center)
        if abs(local[0]) > slot.half_size[0] or abs(local[1]) > slot.half_size[1]:
            continue

        surface = slot.center[2] - slot.half_size[2]
        slot_yaw = math.atan2(slot.rotation[1, 0], slot.rotation[0, 0])
        turn = round(math.degrees(yaw - slot_yaw)) % 360
        anchor = ObjectAnchor(host.id, round(float(local[0]), 3), round(float(local[1]), 3), turn, SURFACE_SLOT)
        if best is None or surface > best[0]:
            best = (surface, anchor)

    return best[1] if best else None


def wall_anchor(layout: Layout, back: float, x: float, y: float, snap_radius: float) -> WallAnchor | None:
    """Return an anchor against the wall whose face is closest to the object's back, within the snap radius.

    back is how far the object's back lies behind its origin, in meters.
    """

    best: tuple[float, WallAnchor] | None = None
    for wall in layout.walls:
        start, end = layout.wall_ends(wall)
        fraction, _ = project_onto_segment(x, y, start.x, start.y, end.x, end.y)
        if not 0.0 < fraction < 1.0:
            continue

        # Which side of the wall the spot is on, and how far its back would be from that face.
        length = layout.wall_length(wall)
        across = ((end.x - start.x) * (y - start.y) - (end.y - start.y) * (x - start.x)) / length
        miss = abs(abs(across) - (wall.thickness / 2 + back))
        if miss > snap_radius:
            continue

        side = "left" if across > 0 else "right"
        anchor = WallAnchor(wall.id, side, snap_to_grid(fraction * length), 0.0)
        if best is None or miss < best[0]:
            best = (miss, anchor)

    return best[1] if best else None


def resting_on(item_id: str, objects: list[PlacedObject]) -> set[str]:
    """Return the ids of the object and every object that rests on it, directly or through others."""

    resting = {item_id}
    changed = True
    while changed:
        changed = False
        for item in objects:
            if isinstance(item.anchor, ObjectAnchor) and item.anchor.object in resting and item.id not in resting:
                resting.add(item.id)
                changed = True

    return resting


def snap_to_grid(value: float) -> float:
    """Round a length to whole grid steps."""

    return round(round(value / GRID_SIZE) * GRID_SIZE, 6)
