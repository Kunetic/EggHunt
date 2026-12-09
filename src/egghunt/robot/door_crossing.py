"""Plans the way across the floor through doors: which to open first, which to drive through, which to avoid.

The floor map doesn't see door leaves (they swing), so a path may run through any doorway.
For every doorway the path crosses, in order:
- the robot comes from the side the door opens away from (the push side), and the door is latched
  or nearly shut: the robot has to open it first, so the route ends at a spot in front of it (see lever_stance),
  driving straight toward the door for the last stretch;
- the door is open enough to pass: the robot drives straight through the doorway, so its body pushes the leaf
  further open instead of catching on it. From the pull side, where the leaf stands, it drives through the gap the
  leaf leaves, between its free edge and the doorway's far side, and comes up to it clear of the leaf. Pushing, it drives on a door's width past the doorway, and plans on around
  the leaf it pushed open (see block_pushed_leaf). Standing in the doorway already, like right after pushing the
  door open with its hand, the robot drives straight on from where it stands, the same way;
- the robot comes from the side the door opens toward (the pull side), and the door is latched or nearly shut: the
  robot pulls it open, so the route ends at a spot near it, driving straight to it for the last stretch. With the
  hinge on the robot's left as it faces the door, it parks facing the door (see pull_stance); with the hinge on its
  right, it parks sideways to the door, facing away from the hinge, its arm pointing at the door (see
  side_pull_stance), since the arm reaches out to the right only;
- the robot comes from the pull side otherwise, and the leaf leaves too narrow a gap: the robot can't take hold of a
  door left ajar, so the doorway counts as blocked and the path is planned around it.
"""

import math
from dataclasses import dataclass, replace
from itertools import pairwise

from egghunt.robot.path_planner import plan_path
from egghunt.robot.stretch_geometry import (
    AHEAD_SIDE_REACH,
    ARM_FORWARD_OFFSET,
    ARM_SIDE_REACH,
    BASE_HALF_WIDTH,
    FORWARD_LEFT_SIDE_REACH,
    STOWED_RADIUS,
    TURNED_SIDE_REACH,
)
from egghunt.world.floor_map import FloorMap
from egghunt.world.world_state import DoorState

NEARLY_SHUT = math.radians(15)  # A pushed door less open than this is opened with the hand first.
# Meters of room the robot keeps on each side, driving through the gap an open leaf leaves, coming from the side the
# door opens toward.
PASS_SIDE_ROOM = 0.05
PASSAGE_BEFORE = 0.6  # Meters before the doorway where the straight drive through it starts.
PASSAGE_AFTER = 0.7  # Meters past the doorway where it ends, coming from the pull side.
# Meters the robot's center stays from a leaf it pushed open: its turning radius with the gripper folded in, and
# some room. Pushing, the straight drive also ends this far past the leaf's width beyond the doorway.
LEAF_CLEARANCE = 0.32
# The robot, driving through the doorway, leaves the leaf it pushes at least this far open: its side passes about
# 17 cm from the middle, and the leaf's free edge slides along it. Driving straight on from where it pushed the door,
# off the middle toward the free edge, it leaves the leaf as little as about 60° open.
PUSHED_LEAF_ANGLES = [math.radians(degrees) for degrees in (60, 65, 70, 75, 80, 85, 90)]
# Meters in front of the doorway the robot parks to open a door: far enough to turn there without its back corners
# sweeping into the leaf. It rolls the rest of the way once its hand is out.
LEVER_STANCE_BACK = 0.4
# Meters further back the straight drive up to the stance starts: arriving head on, the robot is off to the side
# hardly at all, which it couldn't make up for once it faces the door.
STANCE_RUN_UP = 0.3
# Meters further out along a lever on the robot's right, toward its end, the hand presses than the lever spot the
# world state gives. That lever points left, and the hand, with the arm all the way in, can't slide out along it as
# it turns down, so pressing nearer the end is safe, and lighter.
RIGHT_LEVER_FURTHER_OUT = 0.025
# Meters the arm is out when the hand grips a door's lever from the pull side, which sets where the robot parks:
# little, so the arm has room to pull in as the lever swings toward the hinge, while the robot stands near the
# doorway's middle.
PULL_GRIP_EXTENSION = 0.16
# Meters further out along the pull-side lever, toward its end, the hand grips it than the lever spot the world state
# gives: the longer lever arm needs less force, so the lever presses down and springs back up gently in the hand.
PULL_GRIP_OUT = 0.03
# Meters the arm is out when the hand grips the lever of a door hinged on the robot's right, standing sideways to it:
# the arm pulls the door a little open by pulling in, so it starts well out.
SIDE_PULL_ARM = 0.3
# Meters past the middle of the lever's bar, toward the door, the hand grips it from the pull side: the grasp point
# lies at the fingertips' front, and the pads sit behind it.
PULL_GRIP_PAST = 0.025

Point = tuple[float, float]


@dataclass(frozen=True)
class Route:
    """Waypoints to drive, and the door to open at the end of them, if the way goes through a shut door."""

    waypoints: list[Point]
    door_to_open: DoorState | None = None
    pulling: bool = False  # Whether the door to open is pulled open, from the side it opens toward.


def plan_route(floor_map: FloorMap, doors: tuple[DoorState, ...], start: Point, goal: Point) -> Route | None:
    """Plan a route from start to goal through the doors, or return None when there is no way."""

    for door in doors:
        if in_pushed_doorway(door, start) and door.depth_of(*goal) > 0:
            # Drive straight on, the way the door opens, to the door's width and the leaf's clearance past it.
            ahead = math.dist(door.hinge, door.free_edge) + LEAF_CLEARANCE - door.depth_of(*start)
            after = (start[0] + door.opens_to[0] * ahead, start[1] + door.opens_to[1] * ahead)
            onward = plan_route(block_pushed_leaf(floor_map, door), doors, after, goal)
            return Route([after, *onward.waypoints], onward.door_to_open) if onward else None

    blocked_map = floor_map
    for _ in range(len(doors) + 1):
        path = plan_path(blocked_map, start, goal)
        if path is None:
            return None

        crossing = first_crossing([start, *path], doors)
        if crossing is None:
            return Route(path)

        door, pushing = crossing
        shut = door.latched or door.angle < NEARLY_SHUT
        if not pushing and not shut and pull_side_gap(door) < 2 * (BASE_HALF_WIDTH + PASS_SIDE_ROOM):
            blocked_map = block_doorway(blocked_map, door)
            continue

        if shut:
            # Park in front of the door, coming straight at it for the last stretch, to open it from this side.
            stance, (facing_x, facing_y) = (lever_stance(door), door.opens_to) if pushing else parking_for_pull(door)
            run_up = (stance[0] - facing_x * STANCE_RUN_UP, stance[1] - facing_y * STANCE_RUN_UP)
            to_run_up = plan_path(blocked_map, start, run_up)
            if to_run_up:
                return Route([*to_run_up, stance], door, not pushing)
            to_stance = plan_path(blocked_map, start, stance)
            return Route(to_stance, door, not pushing) if to_stance else None

        # Drive straight through the doorway, then plan on from the other side, around a leaf pushed open.
        before, after = passage(door, pushing)
        # From the pull side, the leaf stands out on the robot's side: come up to the gap without cutting across it.
        to_before = plan_path(blocked_map if pushing else block_open_leaf(blocked_map, door), start, before)
        beyond = block_pushed_leaf(blocked_map, door) if pushing else blocked_map
        onward = plan_route(beyond, doors, after, goal)
        if to_before is None or onward is None:
            return None
        return Route([*to_before, after, *onward.waypoints], onward.door_to_open)

    return None


def in_pushed_doorway(door: DoorState, point: Point) -> bool:
    """Tell whether a spot lies in the doorway of a door pushed open, where the robot stands right after pushing it:
    between the doorway's sides, from where the robot parks to open it up to its own radius past the doorway."""

    width = math.dist(door.hinge, door.free_edge)
    middle_x, middle_y = door.middle
    across = (point[0] - middle_x) * (door.free_edge[0] - door.hinge[0]) / width
    across += (point[1] - middle_y) * (door.free_edge[1] - door.hinge[1]) / width
    depth = door.depth_of(*point)
    pushed_open = not door.latched and door.angle >= NEARLY_SHUT

    return pushed_open and abs(across) < width / 2 and -LEVER_STANCE_BACK < depth < STOWED_RADIUS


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


def lever_on_left(door: DoorState) -> bool:
    """Tell whether the lever lies left of the doorway's middle, seen from the side the door is pushed from."""

    x, y, _ = door.lever_on_push_side()
    middle_x, middle_y = door.middle
    push_x, push_y = door.opens_to

    return (x - middle_x) * push_y - (y - middle_y) * push_x < 0


def press_spot(door: DoorState) -> tuple[float, float, float]:
    """Where the hand presses the door's lever, on the side the door is pushed from."""

    x, y, z = door.lever_on_push_side()
    if lever_on_left(door):
        return x, y, z

    # The robot faces the way the door opens; its left is a quarter turn to the left of that.
    push_x, push_y = door.opens_to
    return x - push_y * RIGHT_LEVER_FURTHER_OUT, y + push_x * RIGHT_LEVER_FURTHER_OUT, z


def lever_stance(door: DoorState) -> Point:
    """Where the robot parks to open the door: on the push side, LEVER_STANCE_BACK in front of the doorway, and
    sideways where its hand, pointing at the door with the arm pulled in, comes out beside the lever.

    The robot faces the door. The hand points ahead for a lever on the right, and forward and to the left for one
    on the left, since the arm only reaches out to the right. With the arm in, the robot stays as far from the door's
    frame as it can. Parked a little off, the arm reaches out to make up for it when the hand is short of the lever;
    when the hand is past it, it presses the lever a little nearer the spindle, which still works.
    """

    x, y, _ = press_spot(door)
    middle_x, middle_y = door.middle
    push_x, push_y = door.opens_to
    right_x, right_y = push_y, -push_x
    side_reach = FORWARD_LEFT_SIDE_REACH if lever_on_left(door) else AHEAD_SIDE_REACH
    across = (x - middle_x) * right_x + (y - middle_y) * right_y - side_reach

    return (
        middle_x - push_x * LEVER_STANCE_BACK + right_x * across,
        middle_y - push_y * LEVER_STANCE_BACK + right_y * across,
    )


def hinge_on_left(door: DoorState) -> bool:
    """Tell whether the hinge lies left of the doorway's middle, seen from the side the door is pulled from."""

    middle_x, middle_y = door.middle
    push_x, push_y = door.opens_to

    # Facing the door from the pull side, the robot faces against opens_to; its left is a quarter turn from that.
    return (door.hinge[0] - middle_x) * push_y - (door.hinge[1] - middle_y) * push_x > 0


def pull_grip_spot(door: DoorState) -> tuple[float, float, float]:
    """Where the hand grips the door's lever, on the side the door is pulled from, with the leaf where it is now."""

    x, y, z = door.lever_on_pull_side()
    along, _ = door.leaf_directions(door.angle)
    # The lever points toward the hinge, against the leaf's direction from hinge to free edge.
    return x - along[0] * PULL_GRIP_OUT, y - along[1] * PULL_GRIP_OUT, z


def pull_stance(door: DoorState) -> Point:
    """Where the robot parks to pull the door open: on the pull side, LEVER_STANCE_BACK in front of the doorway, and
    sideways where its hand, turned to point at the door, reaches the lever with the arm out PULL_GRIP_EXTENSION.

    The robot faces the door, so the arm reaches out along the doorway, away from the hinge on its left, toward the
    lever near the free edge.
    """

    x, y, _ = pull_grip_spot(door)
    middle_x, middle_y = door.middle
    push_x, push_y = door.opens_to
    right_x, right_y = -push_y, push_x
    across = (x - middle_x) * right_x + (y - middle_y) * right_y - TURNED_SIDE_REACH - PULL_GRIP_EXTENSION

    return (
        middle_x + push_x * LEVER_STANCE_BACK + right_x * across,
        middle_y + push_y * LEVER_STANCE_BACK + right_y * across,
    )


def side_pull_stance(door: DoorState) -> Point:
    """Where the robot parks to pull open a door hinged on its right: on the pull side, sideways to the door, facing
    along the doorway away from the hinge, so the arm points at the door. The hand, its fingers straight out along the
    arm, then reaches PULL_GRIP_PAST into the lever's bar at its grip spot with the arm out SIDE_PULL_ARM."""

    x, y, _ = pull_grip_spot(door)
    push_x, push_y = door.opens_to
    facing_x, facing_y = side_pull_facing(door)
    out = ARM_SIDE_REACH + SIDE_PULL_ARM - PULL_GRIP_PAST

    return x + push_x * out - facing_x * ARM_FORWARD_OFFSET, y + push_y * out - facing_y * ARM_FORWARD_OFFSET


def side_pull_facing(door: DoorState) -> Point:
    """Which way the robot faces at side_pull_stance: along the doorway, from the hinge toward the free edge."""

    width = math.dist(door.hinge, door.free_edge)

    return (door.free_edge[0] - door.hinge[0]) / width, (door.free_edge[1] - door.hinge[1]) / width


def parking_for_pull(door: DoorState) -> tuple[Point, Point]:
    """Where the robot parks to pull the door open, and which way it faces there."""

    if hinge_on_left(door):
        return pull_stance(door), (-door.opens_to[0], -door.opens_to[1])
    return side_pull_stance(door), side_pull_facing(door)


def free_edge_across(door: DoorState) -> float:
    """How far across the doorway, from the hinge, the open leaf's free edge reaches."""

    return math.dist(door.hinge, door.free_edge) * math.cos(door.angle)


def pull_side_gap(door: DoorState) -> float:
    """The width of the gap an open leaf leaves, between its free edge and the doorway's far side, from the side the
    door opens toward."""

    return math.dist(door.hinge, door.free_edge) - free_edge_across(door)


def passage(door: DoorState, pushing: bool) -> tuple[Point, Point]:
    """Return the spots before and past the doorway, straight across it, for driving through: across its middle when
    pushing, and across the middle of the gap the leaf leaves from the pull side, where the leaf stands."""

    x, y = door.middle
    if not pushing:
        width = math.dist(door.hinge, door.free_edge)
        # The gap's middle lies this far from the doorway's middle, away from the hinge.
        shift = free_edge_across(door) / 2
        x += (door.free_edge[0] - door.hinge[0]) / width * shift
        y += (door.free_edge[1] - door.hinge[1]) / width * shift
    sign = 1 if pushing else -1  # Pushing, the robot drives the way the door opens.
    nx, ny = door.opens_to[0] * sign, door.opens_to[1] * sign
    # Pushing, the leaf ends up on the far side: the robot drives on past it before it turns.
    past = math.dist(door.hinge, door.free_edge) + LEAF_CLEARANCE if pushing else PASSAGE_AFTER

    return (x - nx * PASSAGE_BEFORE, y - ny * PASSAGE_BEFORE), (x + nx * past, y + ny * past)


def block_pushed_leaf(floor_map: FloorMap, door: DoorState) -> FloorMap:
    """Return a copy of the map with the room a pushed-open leaf takes blocked, LEAF_CLEARANCE around it, wherever
    between PUSHED_LEAF_ANGLES the robot leaves it."""

    return block_leaf(floor_map, door, PUSHED_LEAF_ANGLES, LEAF_CLEARANCE)


def block_open_leaf(floor_map: FloorMap, door: DoorState) -> FloorMap:
    """Return a copy of the map with the leaf blocked where it stands now, as far around it as the robot's side stays
    from it passing through the gap it leaves."""

    return block_leaf(floor_map, door, [door.angle], BASE_HALF_WIDTH + PASS_SIDE_ROOM)


def block_leaf(floor_map: FloorMap, door: DoorState, angles: list[float], clearance: float) -> FloorMap:
    """Return a copy of the map with the room the door's leaf takes at each of some angles blocked, some clearance
    around it."""

    blocked = floor_map.blocked.copy()
    rows, columns = blocked.shape
    reach = math.ceil(clearance / floor_map.cell_size)
    width = math.dist(door.hinge, door.free_edge)
    along_x, along_y = (door.free_edge[0] - door.hinge[0]) / width, (door.free_edge[1] - door.hinge[1]) / width
    steps = max(1, int(width / (floor_map.cell_size / 2)))

    for angle in angles:
        leaf_x = along_x * math.cos(angle) + door.opens_to[0] * math.sin(angle)
        leaf_y = along_y * math.cos(angle) + door.opens_to[1] * math.sin(angle)
        for step in range(steps + 1):
            x, y = door.hinge[0] + leaf_x * width * step / steps, door.hinge[1] + leaf_y * width * step / steps
            row, column = floor_map.cell_at(x, y)
            for near_row in range(max(row - reach, 0), min(row + reach + 1, rows)):
                for near_column in range(max(column - reach, 0), min(column + reach + 1, columns)):
                    if math.dist((x, y), floor_map.center_of(near_row, near_column)) <= clearance:
                        blocked[near_row, near_column] = True

    return replace(floor_map, blocked=blocked)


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
