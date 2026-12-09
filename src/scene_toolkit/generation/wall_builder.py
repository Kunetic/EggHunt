"""Turns a finished plan, its rooms and its doors and windows, into a layout like the editor makes.

The walls are the rooms' sides. A layout's walls only connect at shared nodes, so a side is split wherever
another room's corner touches it, and straight pieces of the same kind are joined again where nothing else
meets them. Walls on the outline get the outer thickness, the others the inner one.
Doors and windows are then found in their walls, and measured along them from each wall's start node.
All lengths are in meters.
"""

import math
from dataclasses import dataclass
from itertools import pairwise

from scene_toolkit.generation.plan_geometry import Point, Rect, Stretch, on_stretch
from scene_toolkit.layout.layout_file import Layout, Node, Opening, Wall, check_layout

Segment = tuple[Point, Point]  # A wall piece from its lower to its higher end point.


@dataclass(frozen=True)
class PlacedOpening:
    """A door or window at its final place in the plan.

    A door's hinge sits at its start or its end, and its leaf opens toward a direction.
    """

    id: str
    type: str
    start: Point
    end: Point
    height: float
    sill: float
    hinge_at_start: bool = True
    opens_toward: Point | None = None


def build_layout(
    rooms: list[tuple[Rect, ...]],
    outline: list[Stretch],
    openings: list[PlacedOpening],
    thicknesses: tuple[float, float],
    wall_height: float,
    seed: int,
) -> Layout:
    """Build the layout: walls along every room side, with the doors and windows in them.

    Each room is one or more rectangles; no wall runs between the rectangles of one room.
    Thicknesses are the outer and the inner walls' thickness.
    """

    sides = {
        piece for piece in split_sides([part for parts in rooms for part in parts]) if not inside_one_room(piece, rooms)
    }
    pieces = merge_pieces(sides, outline)
    nodes, walls = name_walls(pieces, thicknesses, wall_height)
    layout = Layout(nodes, walls, [], [], [], seed)
    layout = Layout(nodes, walls, [place_opening(layout, opening) for opening in openings], [], [], seed)
    check_layout(layout)

    return layout


def split_sides(rooms: list[Rect]) -> set[Segment]:
    """Return every room side, cut wherever another room's corner lies on it, without doubles."""

    corners = {
        rounded(corner)
        for room in rooms
        for corner in [(room.x0, room.y0), (room.x1, room.y1), (room.x0, room.y1), (room.x1, room.y0)]
    }
    pieces = set()
    for room in rooms:
        for side in room.sides():
            start, end = sorted((rounded(side.start), rounded(side.end)))
            inside = sorted(corner for corner in corners if start < corner < end and on_stretch(corner, side))
            points = [start, *inside, end]
            pieces |= set(pairwise(points))

    return pieces


def inside_one_room(piece: Segment, rooms: list[tuple[Rect, ...]]) -> bool:
    """Tell whether a wall piece has the same room on both its sides, between two rectangles of a room."""

    # Look a little to either side of the piece's middle.
    (x0, y0), (x1, y1) = piece
    middle = ((x0 + x1) / 2, (y0 + y1) / 2)
    step = (0.0, 0.01) if y0 == y1 else (0.01, 0.0)
    sides = [(middle[0] + step[0] * sign, middle[1] + step[1] * sign) for sign in (-1, 1)]

    return any(all(any(part.contains(side) for part in parts) for side in sides) for parts in rooms)


def rounded(point: Point) -> Point:
    """Round a point to a tenth of a millimeter, so the same corner reached two ways matches."""

    return round(point[0], 4) + 0.0, round(point[1], 4) + 0.0


def merge_pieces(pieces: set[Segment], outline: list[Stretch]) -> list[tuple[Segment, bool]]:
    """Join straight pieces of the same kind where only they meet, and say for each wall whether it's outside."""

    walls = [(piece, is_outside(piece, outline)) for piece in sorted(pieces)]
    joined = True
    while joined:
        joined = False
        ends: dict[Point, list[int]] = {}
        for index, ((start, end), _) in enumerate(walls):
            ends.setdefault(start, []).append(index)
            ends.setdefault(end, []).append(index)

        # Join the first pair of straight, same-kind walls that meet at a point nothing else touches.
        for point, indices in ends.items():
            if len(indices) == 2 and can_join(walls[indices[0]], walls[indices[1]]):
                (first, outside), (second, _) = walls[indices[0]], walls[indices[1]]
                points = sorted({*first, *second} - {point})
                walls = [wall for index, wall in enumerate(walls) if index not in indices] + [
                    ((points[0], points[1]), outside)
                ]
                joined = True
                break

    return sorted(walls)


def is_outside(piece: Segment, outline: list[Stretch]) -> bool:
    """Tell whether a wall piece lies on the outline."""

    middle = ((piece[0][0] + piece[1][0]) / 2, (piece[0][1] + piece[1][1]) / 2)

    return any(on_stretch(middle, side) for side in outline)


def can_join(first: tuple[Segment, bool], second: tuple[Segment, bool]) -> bool:
    """Tell whether two touching walls run the same way and are of the same kind."""

    (a, b), (c, d) = first[0], second[0]
    both_along_x = a[1] == b[1] == c[1] == d[1]
    both_along_y = a[0] == b[0] == c[0] == d[0]

    return first[1] == second[1] and (both_along_x or both_along_y)


def name_walls(
    pieces: list[tuple[Segment, bool]], thicknesses: tuple[float, float], height: float
) -> tuple[dict[str, Node], list[Wall]]:
    """Give the walls' end points and the walls ids, like the editor's: n1, n2, ... and w1, w2, ..."""

    points = sorted({point for segment, _ in pieces for point in segment}, key=lambda point: (point[1], point[0]))
    node_ids = {point: f"n{number + 1}" for number, point in enumerate(points)}
    nodes = {node_ids[point]: Node(node_ids[point], point[0], point[1]) for point in points}
    walls = [
        Wall(f"w{number + 1}", node_ids[start], node_ids[end], thicknesses[0] if outside else thicknesses[1], height)
        for number, ((start, end), outside) in enumerate(pieces)
    ]

    return nodes, walls


def place_opening(layout: Layout, opening: PlacedOpening) -> Opening:
    """Find the wall a door or window sits in, and describe it the way a layout does."""

    for wall in layout.walls:
        start, end = layout.wall_ends(wall)
        stretch = Stretch((start.x, start.y), (end.x, end.y), (0.0, 0.0))
        if on_stretch(opening.start, stretch) and on_stretch(opening.end, stretch):
            break
    else:
        raise ValueError(f"No wall holds {opening.id}")

    # Measure the opening along its wall, from the wall's start node.
    length = layout.wall_length(wall)
    along = ((end.x - start.x) / length, (end.y - start.y) / length)
    reach = [
        (point[0] - start.x) * along[0] + (point[1] - start.y) * along[1] for point in (opening.start, opening.end)
    ]
    offset, width = round(min(reach), 3), round(abs(reach[1] - reach[0]), 3)
    if opening.type == "window":
        return Opening(opening.id, "window", wall.id, offset, width, opening.height, opening.sill)

    # The wall's left side is a quarter turn left of the way it runs; a door opening that way swings left.
    left = (-along[1], along[0])
    swing = "left" if opening.opens_toward[0] * left[0] + opening.opens_toward[1] * left[1] > 0 else "right"
    hinge_reach = reach[0] if opening.hinge_at_start else reach[1]
    hinged_at_wall_start = math.isclose(hinge_reach, min(reach))
    leaf = "left_handed" if hinged_at_wall_start == (swing == "right") else "right_handed"

    return Opening(opening.id, "door", wall.id, offset, width, opening.height, 0.0, leaf, swing)
