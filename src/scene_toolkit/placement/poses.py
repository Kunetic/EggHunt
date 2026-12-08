"""Works out where every object ends up in the world, from its anchor.

An object on the floor, or free in the room, is simply where its anchor says. An object against a wall stands
with its back against the wall's face, so its depth comes from the prefab's footprint.
An object on the ceiling hangs with its top against it, so its height comes from the prefab.
An object anchored to another object follows that object, so the other object is worked out first.
Anchors that go round in a circle are refused.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.layout.placed_objects import (
    CeilingAnchor,
    FloorAnchor,
    FreeAnchor,
    ObjectAnchor,
    PlacedObject,
    WallAnchor,
)
from scene_toolkit.prefabs.prefab_info import PrefabCatalog


@dataclass(frozen=True)
class Pose:
    """Where an object's origin is in the world, and which way it's turned.

    Positions are in meters; yaw is in radians.
    """

    x: float
    y: float
    z: float
    yaw: float


def resolve_poses(layout: Layout, objects: list[PlacedObject], catalog: PrefabCatalog) -> dict[str, Pose]:
    """Return the pose of every object, by id.

    objects can hold the layout's objects and a task's objects together, so task objects can sit on furniture.
    """

    by_id = {item.id: item for item in objects}
    poses: dict[str, Pose] = {}
    in_progress: set[str] = set()

    def pose_of(object_id: str) -> Pose:
        """Return an object's pose, working out the objects it hangs on first."""

        if object_id in poses:
            return poses[object_id]
        if object_id in in_progress:
            raise ValueError(f"Objects are anchored to each other in a circle, through {object_id}")

        in_progress.add(object_id)
        poses[object_id] = anchored_pose(layout, by_id[object_id], catalog, by_id, pose_of)
        in_progress.discard(object_id)

        return poses[object_id]

    for item in objects:
        pose_of(item.id)

    return poses


def anchored_pose(
    layout: Layout,
    item: PlacedObject,
    catalog: PrefabCatalog,
    hosts: dict[str, PlacedObject],
    host_pose: Callable[[str], Pose],
) -> Pose:
    """Return where one object ends up, given the objects it may hang on (by id) and a way to find their poses."""

    anchor = item.anchor
    if isinstance(anchor, FloorAnchor):
        return Pose(anchor.x, anchor.y, 0.0, math.radians(anchor.rotation))
    if isinstance(anchor, FreeAnchor):
        return Pose(anchor.x, anchor.y, anchor.z, math.radians(anchor.rotation))
    if isinstance(anchor, CeilingAnchor):
        top = catalog.describe(item.prefab, item.params).height
        return Pose(anchor.x, anchor.y, layout.ceiling_height - anchor.gap - top, math.radians(anchor.rotation))
    if isinstance(anchor, WallAnchor):
        return pose_against_wall(layout, anchor, catalog.describe(item.prefab, item.params).footprint)

    host = hosts[anchor.object]
    return pose_on_object(anchor, host_pose(host.id), host, catalog)


def pose_against_wall(layout: Layout, anchor: WallAnchor, footprint: tuple[float, float, float, float]) -> Pose:
    """Return the pose of an object standing with its back against one face of a wall.

    An object's back is its +y side, so it's turned to face away from the wall.
    """

    wall = next(wall for wall in layout.walls if wall.id == anchor.wall)
    start, end = layout.wall_ends(wall)
    length = layout.wall_length(wall)
    along_x, along_y = (end.x - start.x) / length, (end.y - start.y) / length

    # Step out from the wall's middle line: half the wall, the gap, and the object's back.
    sign = 1.0 if anchor.side == "left" else -1.0
    out_x, out_y = -along_y * sign, along_x * sign
    distance = wall.thickness / 2 + anchor.gap + footprint[3]
    x = start.x + along_x * anchor.along + out_x * distance
    y = start.y + along_y * anchor.along + out_y * distance

    # Turn the object so its +y side points back at the wall.
    yaw = math.atan2(out_x, -out_y)

    return Pose(x, y, anchor.height, yaw)


def pose_on_object(anchor: ObjectAnchor, host_pose: Pose, host: PlacedObject, catalog: PrefabCatalog) -> Pose:
    """Return the pose of an object placed relative to another object, or on the floor of one of its slots."""

    turn = math.radians(anchor.rotation)
    if anchor.slot is None:
        x, y = rotate(anchor.x, anchor.y, host_pose.yaw)
        return Pose(host_pose.x + x, host_pose.y + y, host_pose.z, host_pose.yaw + turn)

    slots = catalog.describe(host.prefab, host.params).slots
    if anchor.slot not in slots:
        raise ValueError(f"{host.id} has no slot named '{anchor.slot}'")

    # A spot on the slot's bottom face, measured from the slot's middle, then placed with the host.
    slot = slots[anchor.slot].placed((host_pose.x, host_pose.y, host_pose.z), host_pose.yaw)
    point = slot.center + slot.rotation @ np.array([anchor.x, anchor.y, -slot.half_size[2]])
    slot_yaw = math.atan2(slot.rotation[1, 0], slot.rotation[0, 0])

    return Pose(float(point[0]), float(point[1]), float(point[2]), slot_yaw + turn)


def rotate(x: float, y: float, yaw: float) -> tuple[float, float]:
    """Turn a level offset around the vertical axis by a yaw in radians."""

    return x * math.cos(yaw) - y * math.sin(yaw), x * math.sin(yaw) + y * math.cos(yaw)
