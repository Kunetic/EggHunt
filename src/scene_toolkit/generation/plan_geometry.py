"""Rectangles and straight stretches on a floor plan, seen from above.

The apartment generator lays out every room as an upright rectangle on the walls' center lines.
This module answers the plain geometric questions about them: where two rooms touch,
which part of a room lies against the outline, and how to turn a whole plan around.
All lengths are in meters.
"""

from dataclasses import dataclass

Point = tuple[float, float]

# The four directions a side of an upright rectangle can face.
SOUTH, EAST, NORTH, WEST = (0.0, -1.0), (1.0, 0.0), (0.0, 1.0), (-1.0, 0.0)
DIRECTIONS = (SOUTH, EAST, NORTH, WEST)
SAME = 1e-6  # Meters; coordinates closer than this are the same.


@dataclass(frozen=True)
class Rect:
    """An upright rectangle, from its lowest x and y to its highest."""

    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def depth(self) -> float:
        return self.y1 - self.y0

    @property
    def area(self) -> float:
        return self.width * self.depth

    @property
    def center(self) -> Point:
        return (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2

    @property
    def short_side(self) -> float:
        return min(self.width, self.depth)

    @property
    def aspect(self) -> float:
        """How many times longer than wide the rectangle is."""

        return max(self.width, self.depth) / self.short_side

    def sides(self) -> list["Stretch"]:
        """Return the four sides, each with the direction it faces."""

        corners = [(self.x0, self.y0), (self.x1, self.y0), (self.x1, self.y1), (self.x0, self.y1)]

        return [Stretch(corners[i], corners[(i + 1) % 4], DIRECTIONS[i]) for i in range(4)]

    def contains(self, point: Point) -> bool:
        """Tell whether a point lies inside the rectangle, not on its edge."""

        x, y = point
        return self.x0 + SAME < x < self.x1 - SAME and self.y0 + SAME < y < self.y1 - SAME


@dataclass(frozen=True)
class Stretch:
    """A straight, upright piece of line, and the direction its outside (or far side) faces."""

    start: Point
    end: Point
    facing: Point

    @property
    def length(self) -> float:
        return abs(self.end[0] - self.start[0]) + abs(self.end[1] - self.start[1])

    def point_at(self, distance: float) -> Point:
        """Return the point a distance along the stretch from its start."""

        direction = ((self.end[0] - self.start[0]) / self.length, (self.end[1] - self.start[1]) / self.length)

        return self.start[0] + direction[0] * distance, self.start[1] + direction[1] * distance


def on_stretch(point: Point, stretch: Stretch) -> bool:
    """Tell whether a point lies on a stretch, its ends included."""

    (ax, ay), (bx, by) = stretch.start, stretch.end
    within_x = min(ax, bx) - SAME <= point[0] <= max(ax, bx) + SAME
    within_y = min(ay, by) - SAME <= point[1] <= max(ay, by) + SAME

    return within_x and within_y


def overlap(first: Stretch, second: Stretch) -> Stretch | None:
    """Return the part two stretches on the same line share, facing the way the first faces, or None."""

    if first.facing[0] != 0:
        # Both run along y, at the same x.
        if abs(first.start[0] - second.start[0]) > SAME:
            return None
        low = max(min(first.start[1], first.end[1]), min(second.start[1], second.end[1]))
        high = min(max(first.start[1], first.end[1]), max(second.start[1], second.end[1]))
        x = first.start[0]
        return Stretch((x, low), (x, high), first.facing) if high - low > SAME else None

    # Both run along x, at the same y.
    if first.facing[1] == 0 or abs(first.start[1] - second.start[1]) > SAME:
        return None
    low = max(min(first.start[0], first.end[0]), min(second.start[0], second.end[0]))
    high = min(max(first.start[0], first.end[0]), max(second.start[0], second.end[0]))
    y = first.start[1]

    return Stretch((low, y), (high, y), first.facing) if high - low > SAME else None


def shared_stretch(first: Rect, second: Rect) -> Stretch | None:
    """Return where two rectangles touch along a side, facing from the first toward the second, or None."""

    for side in first.sides():
        opposite = (-side.facing[0], -side.facing[1])
        for other in second.sides():
            if other.facing == opposite:
                shared = overlap(side, other)
                if shared:
                    return shared

    return None


def rooms_shared_stretch(first: tuple[Rect, ...], second: tuple[Rect, ...]) -> Stretch | None:
    """Return the longest stretch where two rooms, each made of rectangles, touch, facing from the first, or None."""

    shared = [shared_stretch(a, b) for a in first for b in second]
    shared = [stretch for stretch in shared if stretch]

    return max(shared, key=lambda stretch: stretch.length) if shared else None


def outline_sides(blocks: list[Rect]) -> list[Stretch]:
    """Return the outline of touching rectangles as stretches facing outward: the sides no other block covers."""

    outline = []
    for block in blocks:
        for side in block.sides():
            pieces = [side]
            for other in blocks:
                if other is not block:
                    pieces = [piece for part in pieces for piece in cut_away(part, shared_stretch(block, other))]
            outline += pieces

    return outline


def cut_away(stretch: Stretch, taken: Stretch | None) -> list[Stretch]:
    """Return what's left of a stretch after removing the part another stretch on its line covers."""

    shared = overlap(stretch, taken) if taken and taken.facing == stretch.facing else None
    if shared is None:
        return [stretch]

    # Measure everything along the stretch, from its start.
    along = 1 if stretch.facing[0] != 0 else 0  # A side facing east or west runs along y.
    low, high = sorted((stretch.start[along], stretch.end[along]))
    cut_low, cut_high = sorted((shared.start[along], shared.end[along]))
    pieces = []
    for piece_low, piece_high in ((low, cut_low), (cut_high, high)):
        if piece_high - piece_low > SAME:
            start, end = list(stretch.start), list(stretch.end)
            start[along], end[along] = piece_low, piece_high
            pieces.append(Stretch(tuple(start), tuple(end), stretch.facing))

    return pieces


def outside_stretches(parts: tuple[Rect, ...], outline: list[Stretch]) -> list[Stretch]:
    """Return the pieces of a room's sides that lie on the outline, each facing outward."""

    stretches = []
    for side in (side for part in parts for side in part.sides()):
        for edge in outline:
            if edge.facing == side.facing:
                shared = overlap(side, edge)
                if shared:
                    stretches.append(shared)

    return stretches


@dataclass(frozen=True)
class Turn:
    """A quarter turn count and an optional mirror image, which keep upright rectangles upright."""

    quarter_turns: int
    mirrored: bool

    def point(self, point: Point) -> Point:
        """Turn a point (or a direction) around the plan's origin."""

        x, y = (-point[0], point[1]) if self.mirrored else point
        for _ in range(self.quarter_turns % 4):
            x, y = -y, x

        return x + 0.0, y + 0.0  # Adding 0.0 turns -0.0 into 0.0.

    def rect(self, rect: Rect, shift: Point = (0.0, 0.0)) -> Rect:
        """Turn a rectangle around the plan's origin, then shift it."""

        (ax, ay), (bx, by) = self.point((rect.x0, rect.y0)), self.point((rect.x1, rect.y1))

        return Rect(min(ax, bx) + shift[0], min(ay, by) + shift[1], max(ax, bx) + shift[0], max(ay, by) + shift[1])
