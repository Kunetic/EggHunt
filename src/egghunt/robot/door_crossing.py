"""Plans the way across the floor through doors: which to open first, which to drive through, which to avoid.

The floor map doesn't see door leaves (they swing), so a path may run through any doorway.
For every doorway the path crosses, in order:
- the robot comes from the side the door opens away from (the push side), and the door is latched
  or nearly shut: the robot has to open it first, so the route ends at a spot beside its lever;
- the door is open enough to pass: the robot drives straight through the doorway, so its body pushes the leaf
  further open instead of catching on it;
- the robot comes from the side the door opens toward (the pull side), and the door isn't wide open:
  the robot can't pull doors, so the doorway counts as blocked and the path is planned around it.
"""

import math
from dataclasses import dataclass, replace
from itertools import pairwise

from egghunt.robot.path_planner import plan_path
from egghunt.robot.stretch_geometry import ARM_SIDE_REACH
from egghunt.world.floor_map import FloorMap
from egghunt.world.world_state import DoorState

NEARLY_SHUT = math.radians(15)  # A pushed door less open than this is opened with the arm first.
WIDE_OPEN = math.radians(60)  # A door at least this open can be passed from the side it opens toward.
PASSAGE_BEFORE = 0.6  # Meters before the doorway where the straight drive through it starts.
PASSAGE_AFTER = 0.7  # Meters past the doorway where it ends.
LEVER_STANCE_EXTENSION = 0.08  # Meters the arm is out when it reaches the lever, which sets where the robot parks.

Point = tuple[float, float]


@dataclass(frozen=True)
class Route:
    """Waypoints to drive, and the door to open at the end of them, if the way goes through a shut door."""

    waypoints: list[Point]
    door_to_open: DoorState | None = None


def plan_route(floor_map: FloorMap, doors: tuple[DoorState, ...], start: Point, goal: Point) -> Route | None:
    """Plan a route from start to goal through the doors, or return None when there is no way."""

    blocked_map = floor_map
    for _ in range(len(doors) + 1):
        path = plan_path(blocked_map, start, goal)
        if path is None:
            return None

        crossing = first_crossing([start, *path], doors)
        if crossing is None:
            return Route(path)

        door, pushing = crossing
        if not pushing and door.angle < WIDE_OPEN:
            blocked_map = block_doorway(blocked_map, door)
            continue

        if pushing and (door.latched or door.angle < NEARLY_SHUT):
            to_stance = plan_path(blocked_map, start, lever_stance(door))
            return Route(to_stance, door) if to_stance else None

        # Drive straight through the doorway, then plan on from the other side.
        before, after = passage(door, pushing)
        to_before = plan_path(blocked_map, start, before)
        onward = plan_route(blocked_map, doors, after, goal)
        if to_before is None or onward is None:
            return None
        return Route([*to_before, after, *onward.waypoints], onward.door_to_open)

    return None


def first_crossing(points: list[Point], doors: tuple[DoorState, ...]) -> tuple[DoorState, bool] | None:
    """Return the first door whose doorway a path crosses, and whether it's crossed from the push side."""

    for start, end in pairwise(points):
        crossed = [door for door in doors if segments_cross(start, end, door.hinge, door.free_edge)]
        if crossed:
            # Of two doorways on one stretch, the nearer one comes first.
            door = min(crossed, key=lambda item: math.dist(start, item.middle))
            return door, door.depth_of(*start) < 0

    return None


def segments_cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    """Tell whether the line from a to b crosses the line from c to d."""

    def side(p: Point, q: Point, r: Point) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def lever_stance(door: DoorState) -> Point:
    """Where the robot parks to press the lever: on the push side, an arm's length back from it."""

    x, y, _ = door.lever_on_push_side()
    distance = ARM_SIDE_REACH + LEVER_STANCE_EXTENSION

    return x - door.opens_to[0] * distance, y - door.opens_to[1] * distance


def passage(door: DoorState, pushing: bool) -> tuple[Point, Point]:
    """Return the spots before and past the doorway's middle, straight across it, for driving through."""

    x, y = door.middle
    sign = 1 if pushing else -1  # Pushing, the robot drives the way the door opens.
    nx, ny = door.opens_to[0] * sign, door.opens_to[1] * sign

    return (x - nx * PASSAGE_BEFORE, y - ny * PASSAGE_BEFORE), (x + nx * PASSAGE_AFTER, y + ny * PASSAGE_AFTER)


def block_doorway(floor_map: FloorMap, door: DoorState) -> FloorMap:
    """Return a copy of the map with the doorway blocked, a cell either side of it so no diagonal step slips past."""

    blocked = floor_map.blocked.copy()
    steps = max(1, int(math.dist(door.hinge, door.free_edge) / (floor_map.cell_size / 2)))
    for step in range(steps + 1):
        x = door.hinge[0] + (door.free_edge[0] - door.hinge[0]) * step / steps
        y = door.hinge[1] + (door.free_edge[1] - door.hinge[1]) * step / steps
        row, column = floor_map.cell_at(x, y)
        blocked[max(row - 1, 0) : row + 2, max(column - 1, 0) : column + 2] = True

    return replace(floor_map, blocked=blocked)
