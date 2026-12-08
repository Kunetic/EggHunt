"""Snaps points in a layout to useful places.

When you click or drop something in the layout editor, the point is moved
to the nearest wall corner, onto a nearby wall, or onto the grid.
This keeps walls connected instead of ending a few millimeters apart.
All distances are in meters.
"""

import math
from dataclasses import dataclass

from scene_toolkit.layout.layout_file import Layout, Node, Wall

GRID_SIZE = 0.1


@dataclass(frozen=True)
class Snap:
    """Where a point ended up after snapping.

    Node is set when the point landed on an existing node.
    Wall is set when the point landed somewhere along a wall.
    """

    x: float
    y: float
    node: str | None = None
    wall: str | None = None


def snap_point(layout: Layout, x: float, y: float, radius: float, ignore_nodes: frozenset[str] = frozenset()) -> Snap:
    """Snap a point to a nearby node, then to a nearby wall, and otherwise to the grid.

    Ignored nodes, and the walls attached to them, are skipped.
    That's used while moving a node, so it doesn't snap to itself.
    """

    node = find_nearest_node(layout, x, y, radius, ignore_nodes)
    if node is not None:
        return Snap(node.x, node.y, node=node.id)

    wall_snap = find_nearest_wall_point(layout, x, y, radius, ignore_nodes)
    if wall_snap is not None:
        return wall_snap

    return Snap(*snap_to_grid(x, y))


def find_nearest_node(layout: Layout, x: float, y: float, radius: float, ignore_nodes: frozenset[str]) -> Node | None:
    """Return the closest node within the radius, if any."""

    candidates = [node for node in layout.nodes.values() if node.id not in ignore_nodes]
    distances = [(math.hypot(node.x - x, node.y - y), node) for node in candidates]
    distances = [(distance, node) for distance, node in distances if distance <= radius]

    return min(distances, key=lambda item: item[0])[1] if distances else None


def find_nearest_wall_point(
    layout: Layout, x: float, y: float, radius: float, ignore_nodes: frozenset[str]
) -> Snap | None:
    """Return the closest point on a wall within the radius, if any.

    Near the middle of a wall the point snaps to the exact middle.
    Elsewhere it snaps to whole grid steps measured along the wall.
    """

    best: tuple[float, Snap] | None = None
    for wall in layout.walls:
        if wall.start in ignore_nodes or wall.end in ignore_nodes:
            continue

        # Find the spot on the wall closest to the point; skip the wall's own end points.
        start, end = layout.wall_ends(wall)
        fraction, distance = project_onto_segment(x, y, start.x, start.y, end.x, end.y)
        if distance > radius or not 0 < fraction < 1:
            continue

        # Prefer the middle, otherwise round the position along the wall to the grid.
        length = layout.wall_length(wall)
        along = fraction * length
        if abs(along - length / 2) <= radius:
            along = length / 2
        else:
            along = min(max(round(along / GRID_SIZE) * GRID_SIZE, GRID_SIZE / 2), length - GRID_SIZE / 2)

        point = (start.x + (end.x - start.x) * along / length, start.y + (end.y - start.y) * along / length)
        if best is None or distance < best[0]:
            best = (distance, Snap(point[0], point[1], wall=wall.id))

    return best[1] if best else None


def find_nearest_wall(layout: Layout, x: float, y: float, radius: float) -> tuple[Wall, float] | None:
    """Return the closest wall within the radius and how far along it the closest spot is, if any."""

    best: tuple[float, Wall, float] | None = None
    for wall in layout.walls:
        start, end = layout.wall_ends(wall)
        fraction, distance = project_onto_segment(x, y, start.x, start.y, end.x, end.y)
        if distance <= radius and (best is None or distance < best[0]):
            best = (distance, wall, fraction * layout.wall_length(wall))

    return (best[1], best[2]) if best else None


def snap_to_grid(x: float, y: float) -> tuple[float, float]:
    """Round a point to the nearest grid crossing."""

    return round(round(x / GRID_SIZE) * GRID_SIZE, 6), round(round(y / GRID_SIZE) * GRID_SIZE, 6)


def snap_angle(
    start: tuple[float, float], x: float, y: float, step_degrees: float = 45, tolerance_degrees: float = 5
) -> tuple[float, float]:
    """Straighten a line from start to a point when it's almost at a multiple of the step angle.

    The length of the line stays the same.
    """

    delta_x, delta_y = x - start[0], y - start[1]
    length = math.hypot(delta_x, delta_y)
    angle = math.degrees(math.atan2(delta_y, delta_x))
    nearest = round(angle / step_degrees) * step_degrees

    if length == 0 or abs(angle - nearest) > tolerance_degrees:
        return x, y

    radians = math.radians(nearest)

    return round(start[0] + length * math.cos(radians), 6), round(start[1] + length * math.sin(radians), 6)


def project_onto_segment(
    x: float, y: float, start_x: float, start_y: float, end_x: float, end_y: float
) -> tuple[float, float]:
    """Find the spot on a line segment closest to a point.

    Returns how far along the segment that spot is (0 at the start, 1 at the end)
    and the distance from the point to that spot.
    """

    delta_x, delta_y = end_x - start_x, end_y - start_y
    length_squared = delta_x**2 + delta_y**2
    if length_squared == 0:
        return 0.0, math.hypot(x - start_x, y - start_y)

    fraction = ((x - start_x) * delta_x + (y - start_y) * delta_y) / length_squared
    fraction = min(max(fraction, 0.0), 1.0)
    closest_x, closest_y = start_x + fraction * delta_x, start_y + fraction * delta_y

    return fraction, math.hypot(x - closest_x, y - closest_y)
