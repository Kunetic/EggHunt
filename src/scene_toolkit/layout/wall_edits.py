"""Edits the walls of a layout: adding, moving, deleting, splitting and merging.

Walls only ever connect at shared nodes. Starting a wall on the middle of another wall
splits that wall in two at a new node, which makes a T-junction.
When a node is left with two walls in a straight line, they are merged back into one.
Every function returns a new layout; the old one is left unchanged, which makes undo easy.
"""

import math
from dataclasses import replace

from scene_toolkit.layout.layout_file import Layout, Node, Opening, Wall
from scene_toolkit.layout.snapping import (
    GRID_SIZE,
    Snap,
    project_onto_segment,
    snap_angle,
    snap_point,
)

DEFAULT_THICKNESS = 0.1
DEFAULT_HEIGHT = 2.5
STRAIGHT_TOLERANCE = 1e-6  # How far from a straight line two walls may bend and still count as one line.


def add_wall(
    layout: Layout, start: tuple[float, float], end: tuple[float, float], snap_radius: float
) -> tuple[Layout, str]:
    """Add a wall between two points and return the new layout and the wall's end node.

    Both points snap to nodes, walls or the grid. The end node is returned so
    the editor can keep drawing the next wall from there.
    """

    # Place the start point, splitting a wall if it lands on one.
    layout, start_id = place_node(layout, snap_point(layout, *start, snap_radius))

    # Place the end point; when it lands on nothing, straighten the wall to a 45 degree step.
    end_snap = snap_point(layout, *end, snap_radius)
    if end_snap.node is None and end_snap.wall is None:
        start_node = layout.nodes[start_id]
        end_snap = Snap(*snap_angle((start_node.x, start_node.y), end_snap.x, end_snap.y))
    layout, end_id = place_node(layout, end_snap)

    # Refuse walls that would have no length or already exist.
    if start_id == end_id:
        raise ValueError("A wall needs two different points")
    if wall_between(layout, start_id, end_id) is not None:
        raise ValueError("There is already a wall between these points")

    wall = Wall(layout.new_id("w"), start_id, end_id, DEFAULT_THICKNESS, DEFAULT_HEIGHT)

    return replace(layout, walls=[*layout.walls, wall]), end_id


def place_node(layout: Layout, snap: Snap) -> tuple[Layout, str]:
    """Return a node at the snapped spot: an existing node, a new node splitting a wall, or a free new node."""

    if snap.node is not None:
        return layout, snap.node

    if snap.wall is not None:
        return split_wall(layout, snap.wall, snap.x, snap.y)

    node = Node(layout.new_id("n"), snap.x, snap.y)

    return replace(layout, nodes={**layout.nodes, node.id: node}), node.id


def split_wall(layout: Layout, wall_id: str, x: float, y: float) -> tuple[Layout, str]:
    """Split a wall in two at the point closest to (x, y) and return the new node between them.

    Doors and windows move to the half they sit in.
    Splitting straight through a door or window is refused.
    """

    # Put a new node on the wall.
    wall = find_wall(layout, wall_id)
    start, end = layout.wall_ends(wall)
    fraction, _ = project_onto_segment(x, y, start.x, start.y, end.x, end.y)
    node = Node(layout.new_id("n"), start.x + fraction * (end.x - start.x), start.y + fraction * (end.y - start.y))

    # The first half keeps the wall's id; the second half is a new wall.
    first_half = replace(wall, end=node.id)
    second_half = Wall(layout.new_id("w"), node.id, wall.end, wall.thickness, wall.height)
    split_at = fraction * layout.wall_length(wall)

    # Move each opening to the half it sits in.
    openings = []
    for opening in layout.openings:
        if opening.wall != wall.id or opening.offset + opening.width <= split_at:
            openings.append(opening)
        elif opening.offset >= split_at:
            openings.append(replace(opening, wall=second_half.id, offset=opening.offset - split_at))
        else:
            raise ValueError(f"A wall can't connect through a {opening.type}")

    walls = [first_half if item.id == wall.id else item for item in layout.walls] + [second_half]

    return replace(layout, nodes={**layout.nodes, node.id: node}, walls=walls, openings=openings), node.id


def move_node(layout: Layout, node_id: str, x: float, y: float, snap_radius: float) -> Layout:
    """Move a node, stretching every wall connected to it.

    Dropping a node onto another node or onto a wall connects them.
    """

    snap = snap_point(layout, x, y, snap_radius, ignore_nodes=frozenset({node_id}))

    # Dropped on another node or a wall: join the moved node into it.
    if snap.node is not None or snap.wall is not None:
        layout, target_id = place_node(layout, snap)
        return merge_nodes(layout, keep=target_id, drop=node_id)

    node = replace(layout.nodes[node_id], x=snap.x, y=snap.y)

    return replace(layout, nodes={**layout.nodes, node_id: node})


def move_wall(layout: Layout, wall_id: str, delta_x: float, delta_y: float) -> Layout:
    """Shift a wall by moving both of its nodes; connected walls stretch along.

    The shift is rounded to whole grid steps.
    """

    delta_x, delta_y = round(delta_x / GRID_SIZE) * GRID_SIZE, round(delta_y / GRID_SIZE) * GRID_SIZE
    wall = find_wall(layout, wall_id)

    nodes = dict(layout.nodes)
    for node_id in (wall.start, wall.end):
        node = nodes[node_id]
        nodes[node_id] = replace(node, x=round(node.x + delta_x, 6), y=round(node.y + delta_y, 6))

    return replace(layout, nodes=nodes)


def delete_node(layout: Layout, node_id: str) -> Layout:
    """Delete a node and every wall connected to it."""

    neighbors = {wall.start if wall.end == node_id else wall.end for wall in layout.walls_at(node_id)}
    layout = remove_walls(layout, {wall.id for wall in layout.walls_at(node_id)})
    layout = replace(layout, nodes={key: node for key, node in layout.nodes.items() if key != node_id})

    return tidy_nodes(layout, neighbors)


def delete_wall(layout: Layout, wall_id: str) -> Layout:
    """Delete a wall and the doors and windows in it."""

    wall = find_wall(layout, wall_id)
    layout = remove_walls(layout, {wall_id})

    return tidy_nodes(layout, {wall.start, wall.end})


def merge_nodes(layout: Layout, keep: str, drop: str) -> Layout:
    """Join one node into another: walls of the dropped node now use the kept node.

    Walls that end up with no length, or that double another wall, are removed.
    """

    # Point the dropped node's walls at the kept node.
    walls = [
        replace(wall, start=keep if wall.start == drop else wall.start, end=keep if wall.end == drop else wall.end)
        for wall in layout.walls
    ]

    # Find walls that collapsed to a point or now run between the same two nodes as another wall.
    seen, removed = set(), set()
    for wall in walls:
        pair = frozenset((wall.start, wall.end))
        if len(pair) < 2 or pair in seen:
            removed.add(wall.id)
        seen.add(pair)

    nodes = {key: node for key, node in layout.nodes.items() if key != drop}
    layout = remove_walls(replace(layout, nodes=nodes, walls=walls), removed)

    return tidy_nodes(layout, {keep})


def remove_walls(layout: Layout, wall_ids: set[str]) -> Layout:
    """Remove walls and the doors and windows in them."""

    walls = [wall for wall in layout.walls if wall.id not in wall_ids]
    openings = [opening for opening in layout.openings if opening.wall not in wall_ids]

    return replace(layout, walls=walls, openings=openings)


def tidy_nodes(layout: Layout, node_ids: set[str]) -> Layout:
    """Clean up nodes after walls were removed or joined.

    Nodes without walls are removed. Nodes between two walls in a straight line are merged away.
    """

    for node_id in node_ids:
        if node_id not in layout.nodes:
            continue

        if not layout.walls_at(node_id):
            layout = replace(layout, nodes={key: node for key, node in layout.nodes.items() if key != node_id})
        else:
            layout = merge_straight_walls(layout, node_id)

    return layout


def merge_straight_walls(layout: Layout, node_id: str) -> Layout:
    """Join the two walls at a node into one wall when they form a straight line.

    Only walls with the same thickness and height are joined. Doors and windows keep their place.
    """

    walls = layout.walls_at(node_id)
    if len(walls) != 2 or not can_join(layout, node_id, walls[0], walls[1]):
        return layout

    # The joined wall runs from the far end of the first wall to the far end of the second.
    first, second = walls
    first_far = other_end(first, node_id)
    second_far = other_end(second, node_id)
    joined = replace(first, start=first_far, end=second_far)

    # Measure every opening's offset from the start of the joined wall.
    first_length = layout.wall_length(first)
    openings = []
    for opening in layout.openings:
        if opening.wall == first.id:
            opening = replace(opening, offset=offset_from(opening, layout.wall_length(first), first.start == first_far))
        elif opening.wall == second.id:
            offset = offset_from(opening, layout.wall_length(second), second.start == node_id)
            opening = replace(opening, wall=joined.id, offset=first_length + offset)
        openings.append(opening)

    walls = [joined if wall.id == first.id else wall for wall in layout.walls if wall.id != second.id]
    nodes = {key: node for key, node in layout.nodes.items() if key != node_id}

    return replace(layout, nodes=nodes, walls=walls, openings=openings)


def can_join(layout: Layout, node_id: str, first: Wall, second: Wall) -> bool:
    """Tell whether two walls meeting at a node continue each other in a straight line."""

    if (first.thickness, first.height) != (second.thickness, second.height):
        return False

    first_far, second_far = other_end(first, node_id), other_end(second, node_id)
    if first_far == second_far:
        return False

    # The walls are straight when the turn at the node is zero and they point away from each other.
    node, a, b = layout.nodes[node_id], layout.nodes[first_far], layout.nodes[second_far]
    in_x, in_y = node.x - a.x, node.y - a.y
    out_x, out_y = b.x - node.x, b.y - node.y
    cross = (in_x * out_y - in_y * out_x) / (math.hypot(in_x, in_y) * math.hypot(out_x, out_y))
    dot = in_x * out_x + in_y * out_y

    return abs(cross) < STRAIGHT_TOLERANCE and dot > 0


def offset_from(opening: Opening, wall_length: float, same_direction: bool) -> float:
    """Return an opening's offset when its wall is read in a chosen direction.

    When the wall is read backwards, the offset is measured from the other end.
    """

    return opening.offset if same_direction else wall_length - opening.offset - opening.width


def other_end(wall: Wall, node_id: str) -> str:
    """Return the node at the other end of a wall."""

    return wall.end if wall.start == node_id else wall.start


def wall_between(layout: Layout, first_id: str, second_id: str) -> Wall | None:
    """Return the wall connecting two nodes, if there is one."""

    for wall in layout.walls:
        if {wall.start, wall.end} == {first_id, second_id}:
            return wall

    return None


def find_wall(layout: Layout, wall_id: str) -> Wall:
    """Return the wall with this id, or raise when it doesn't exist."""

    for wall in layout.walls:
        if wall.id == wall_id:
            return wall

    raise ValueError(f"Unknown wall {wall_id}")
