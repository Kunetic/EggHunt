"""Keeps anchors pointing at something real after the layout is edited.

Two things can go wrong when walls or objects change:
- a wall is split in two, or two walls are joined into one. An object against it then
  finds the wall that now runs through its old spot, and its side of that wall;
- a wall or an object is deleted. Whatever was anchored to it stays where it was, now on the floor.
Moving walls or nodes needs nothing: their ids stay the same, so the objects follow them.
"""

import math
from dataclasses import replace

from scene_toolkit.layout.layout_file import Layout, Wall
from scene_toolkit.layout.placed_objects import FloorAnchor, ObjectAnchor, PlacedObject, WallAnchor
from scene_toolkit.layout.snapping import project_onto_segment
from scene_toolkit.placement.poses import Pose

ON_WALL = 1e-6  # Meters; how close a spot must be to a wall's middle line to count as on it.


def reattach_wall_anchors(before: Layout, after: Layout, objects: list[PlacedObject]) -> list[PlacedObject]:
    """Return the objects with their wall anchors moved to the walls that replaced a split or joined wall."""

    walls_after = {wall.id: wall for wall in after.walls}
    reattached = []
    for item in objects:
        anchor = item.anchor
        if isinstance(anchor, WallAnchor) and wall_was_replaced(before, walls_after, anchor.wall):
            anchor = find_new_wall(before, after, anchor) or anchor
        reattached.append(replace(item, anchor=anchor))

    return reattached


def wall_was_replaced(before: Layout, walls_after: dict[str, Wall], wall_id: str) -> bool:
    """Tell whether a wall is gone, or now runs between other nodes, as after a split or a join."""

    old = next(wall for wall in before.walls if wall.id == wall_id)
    new = walls_after.get(wall_id)

    return new is None or (new.start, new.end) != (old.start, old.end)


def find_new_wall(before: Layout, after: Layout, anchor: WallAnchor) -> WallAnchor | None:
    """Return the anchor on the wall that now runs through the anchor's old spot, or None when no wall does."""

    # The old spot on the wall's middle line, and the direction pointing out to the object's side.
    old = next(wall for wall in before.walls if wall.id == anchor.wall)
    start, end = before.wall_ends(old)
    length = before.wall_length(old)
    along_x, along_y = (end.x - start.x) / length, (end.y - start.y) / length
    spot_x, spot_y = start.x + along_x * anchor.along, start.y + along_y * anchor.along
    sign = 1.0 if anchor.side == "left" else -1.0
    out_x, out_y = -along_y * sign, along_x * sign

    for wall in after.walls:
        new_start, new_end = after.wall_ends(wall)
        fraction, distance = project_onto_segment(spot_x, spot_y, new_start.x, new_start.y, new_end.x, new_end.y)
        if distance > ON_WALL:
            continue

        # The object's side is "left" when its outward direction agrees with the new wall's left.
        new_length = after.wall_length(wall)
        left_x, left_y = -(new_end.y - new_start.y) / new_length, (new_end.x - new_start.x) / new_length
        side = "left" if out_x * left_x + out_y * left_y > 0 else "right"

        return replace(anchor, wall=wall.id, side=side, along=round(fraction * new_length, 6))

    return None


def release_orphans(
    after: Layout, objects: list[PlacedObject], known_ids: set[str], poses_before: dict[str, Pose]
) -> list[PlacedObject]:
    """Return the objects with anchors to deleted walls or objects swapped for floor anchors where they stood.

    known_ids are the objects that may still be anchored to; poses_before is where everything stood before the edit.
    """

    wall_ids = {wall.id for wall in after.walls}
    kept = []
    for item in objects:
        anchor = item.anchor
        lost_wall = isinstance(anchor, WallAnchor) and anchor.wall not in wall_ids
        lost_host = isinstance(anchor, ObjectAnchor) and anchor.object not in known_ids
        if lost_wall or lost_host:
            pose = poses_before[item.id]
            anchor = FloorAnchor(round(pose.x, 6), round(pose.y, 6), round(math.degrees(pose.yaw)) % 360)
        kept.append(replace(item, anchor=anchor))

    return kept
