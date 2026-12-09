"""Tests for planning routes through doors: open a shut door from either side, pass open ones, avoid ajar pull doors.

The door rooms are two rooms, one above the other, with a door in the wall between them at y = 2.5,
from x = 2.7 to 3.6. The door is left-handed and opens into the upper room, so it's pushed open from below.
"""

import math
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import mujoco
import numpy as np
import pytest

from egghunt.robot.control_loop import MAP_MARGIN
from egghunt.robot.door_crossing import (
    LEAF_CLEARANCE,
    LEVER_STANCE_BACK,
    PASS_SIDE_ROOM,
    PASSAGE_AFTER,
    PASSAGE_BEFORE,
    PULL_GRIP_EXTENSION,
    PULL_GRIP_OUT,
    hinge_on_left,
    lever_on_left,
    lever_stance,
    plan_route,
    press_spot,
    pull_grip_spot,
    pull_stance,
    side_pull_facing,
    side_pull_stance,
)
from egghunt.robot.stretch_geometry import (
    AHEAD_SIDE_REACH,
    ARM_FORWARD_OFFSET,
    ARM_SIDE_REACH,
    BASE_HALF_WIDTH,
    FORWARD_LEFT_SIDE_REACH,
    STOWED_RADIUS,
    TURNED_SIDE_REACH,
)
from egghunt.task.task_scene import load_task_scene
from egghunt.world.floor_map import FloorMap, build_floor_map
from egghunt.world.sim_reader import read_world_state
from egghunt.world.world_state import DoorState

DOOR_TASK = Path(__file__).parent / "data" / "door_rooms" / "tasks" / "door_task.json"
# The same rooms, but the door is right-handed, and its doorway runs from x = 1.6 to 2.5, away from the corner.
SIDE_PULL_TASK = Path(__file__).parent / "data" / "side_pull_rooms" / "tasks" / "side_pull_task.json"
LOWER_ROOM = (1.0, 1.2)
UPPER_ROOM = (0.6, 3.3)


@pytest.fixture(scope="module")
def door_world() -> tuple[FloorMap, DoorState]:
    """The door rooms' floor map and their door, as the robot knows them at the start."""

    return load_world(DOOR_TASK)


@pytest.fixture(scope="module")
def side_pull_world() -> tuple[FloorMap, DoorState]:
    """The side-pull rooms' floor map and their door, as the robot knows them at the start."""

    return load_world(SIDE_PULL_TASK)


def load_world(path: Path) -> tuple[FloorMap, DoorState]:
    """A task's floor map and its first door, as the robot knows them at the start, or skip when Menagerie isn't
    installed."""

    try:
        scene = load_task_scene(path)
    except FileNotFoundError as error:
        pytest.skip(str(error))
    model = scene.spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    world = read_world_state(model, data, {})

    return build_floor_map(model, data, STOWED_RADIUS + MAP_MARGIN), world.doors[0]


def test_door_is_read_from_the_simulation(door_world: tuple[FloorMap, DoorState]) -> None:
    _, door = door_world

    # Hinged at the end nearer x = 3.6, inside the 2 cm lining, on the wall's upper face.
    assert door.hinge == pytest.approx((3.58, 2.55))
    assert door.free_edge == pytest.approx((2.72, 2.55))
    assert door.opens_to == pytest.approx((0.0, 1.0))
    assert door.latched and door.angle == pytest.approx(0.0, abs=1e-6)
    # The lever on the lower face, near the free edge, at handle height.
    x, y, z = door.lever_on_push_side()
    assert 2.75 < x < 2.95 and y < 2.5 and z == pytest.approx(1.0, abs=0.01)


def test_shut_door_on_the_push_side_is_opened_first(door_world: tuple[FloorMap, DoorState]) -> None:
    floor_map, door = door_world

    route = plan_route(floor_map, (door,), LOWER_ROOM, UPPER_ROOM)

    assert route.door_to_open == door
    assert route.waypoints[-1] == pytest.approx(lever_stance(door))


def test_robot_parks_in_front_of_the_door_with_its_hand_beside_the_lever(
    door_world: tuple[FloorMap, DoorState],
) -> None:
    _, door = door_world
    mirrored = replace(
        door, hinge=door.free_edge, free_edge=door.hinge, levers=tuple(mirror(lever) for lever in door.levers)
    )

    # Facing the door, which opens to +y, the robot's right is +x. The test door's lever lies left of the doorway's
    # middle, so the hand points forward and to the left; on the mirrored door it lies right, and the hand points ahead.
    for case, side_reach in ((door, FORWARD_LEFT_SIDE_REACH), (mirrored, AHEAD_SIDE_REACH)):
        x, y = lever_stance(case)
        lever_x, _, _ = press_spot(case)
        assert y == pytest.approx(case.middle[1] - LEVER_STANCE_BACK)
        assert x + side_reach == pytest.approx(lever_x)  # With the arm pulled in.
    assert lever_on_left(door) and not lever_on_left(mirrored)
    # On the right, the hand presses further out along the lever, toward its end, which points left.
    assert press_spot(door) == door.lever_on_push_side()
    assert press_spot(mirrored)[0] < mirrored.lever_on_push_side()[0]


def mirror(point: tuple[float, float, float]) -> tuple[float, float, float]:
    """Mirror a point of the test door across the line through its doorway's middle, x = 3.15."""

    return 6.3 - point[0], point[1], point[2]


def test_open_door_is_driven_straight_through(door_world: tuple[FloorMap, DoorState]) -> None:
    floor_map, door = door_world
    ajar = replace(door, latched=False, angle=math.radians(30))

    route = plan_route(floor_map, (ajar,), LOWER_ROOM, UPPER_ROOM)

    assert route.door_to_open is None
    assert route.waypoints[-1] == UPPER_ROOM
    # Through the doorway's middle, from 0.6 m before it to the door's width and the leaf's clearance past it.
    middle_x = (door.hinge[0] + door.free_edge[0]) / 2
    past = math.dist(door.hinge, door.free_edge) + LEAF_CLEARANCE
    assert any(point == pytest.approx((middle_x, 2.55 + past)) for point in route.waypoints)


def test_robot_in_the_doorway_after_pushing_drives_straight_on(door_world: tuple[FloorMap, DoorState]) -> None:
    floor_map, door = door_world
    pushed = replace(door, latched=False, angle=math.radians(20))
    # Where the robot stands right after pushing the door open: a little past the doorway, off toward the free edge.
    start = (door.middle[0] - 0.21, 2.55 + 0.08)

    route = plan_route(floor_map, (pushed,), start, UPPER_ROOM)

    assert route.door_to_open is None
    assert route.waypoints[-1] == UPPER_ROOM
    # Straight ahead, without turning toward the doorway's middle, to the door's width and the leaf's clearance past it.
    past = math.dist(door.hinge, door.free_edge) + LEAF_CLEARANCE
    assert route.waypoints[0] == pytest.approx((start[0], 2.55 + past))


def test_robot_drives_around_the_leaf_it_pushed_open() -> None:
    # A made-up floor: a wall along y = 2.55 with a doorway from x = 2.72 to 3.58, hinged on the left, so the leaf,
    # pushed wide open, stands on the side of the upper room the robot heads to.
    floor_map = FloorMap(origin=(0.0, 0.0), cell_size=0.05, blocked=np.zeros((120, 120), dtype=bool))
    floor_map.blocked[44:58, :] = True  # The wall, grown by the robot's radius.
    floor_map.blocked[44:58, 59:66] = False  # The free part of the doorway, around its middle.
    door = DoorState(
        id="door1",
        hinge=(2.72, 2.55),
        free_edge=(3.58, 2.55),
        opens_to=(0.0, 1.0),
        angle=math.radians(30),
        latched=False,
        levers=((3.4, 2.47, 1.0), (3.4, 2.63, 1.0)),
    )
    leaf_end = (door.hinge[0], door.hinge[1] + math.dist(door.hinge, door.free_edge))
    goal = (2.0, 3.0)

    route = plan_route(floor_map, (door,), (3.15, 1.5), goal)

    assert route.waypoints[-1] == goal
    # Past the doorway, the route keeps clear of the leaf standing wide open, to within a cell of the map.
    beyond = [point for point in route.waypoints if point[1] > 2.6]
    for start, end in pairwise([door.middle, *beyond]):
        for step in range(21):
            point = (start[0] + (end[0] - start[0]) * step / 20, start[1] + (end[1] - start[1]) * step / 20)
            assert distance_to_segment(point, door.hinge, leaf_end) > LEAF_CLEARANCE - floor_map.cell_size


def distance_to_segment(point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    """How far a point is from the line between a and b."""

    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.dist(point, (a[0] + t * dx, a[1] + t * dy))


def test_shut_door_on_the_pull_side_is_pulled_open(door_world: tuple[FloorMap, DoorState]) -> None:
    floor_map, door = door_world

    route = plan_route(floor_map, (door,), UPPER_ROOM, LOWER_ROOM)

    assert route.door_to_open == door and route.pulling
    assert route.waypoints[-1] == pytest.approx(pull_stance(door))
    # Facing the door from above, toward -y, the robot's right is -x and the hinge, at the larger x, is on its left.
    assert hinge_on_left(door)
    # The hand grips the pull-side lever toward its end, which points at the hinge.
    lever_x, lever_y, lever_z = door.lever_on_pull_side()
    assert lever_y > door.middle[1]
    assert pull_grip_spot(door) == pytest.approx((lever_x + PULL_GRIP_OUT, lever_y, lever_z))
    # In front of the doorway, a little off its middle toward the hinge, with the hand turned to point ahead and the
    # arm out a little, at the grip spot.
    x, y = pull_stance(door)
    assert y == pytest.approx(door.middle[1] + LEVER_STANCE_BACK)
    assert x - TURNED_SIDE_REACH - PULL_GRIP_EXTENSION == pytest.approx(lever_x + PULL_GRIP_OUT)
    assert door.middle[0] < x < door.hinge[0]


def test_door_hinged_on_the_right_is_pulled_open_standing_sideways(
    side_pull_world: tuple[FloorMap, DoorState],
) -> None:
    floor_map, door = side_pull_world

    route = plan_route(floor_map, (door,), UPPER_ROOM, LOWER_ROOM)

    # Facing the door from above, the hinge, at the smaller x, is on the robot's right.
    assert not hinge_on_left(door)
    assert route.door_to_open == door and route.pulling
    assert route.waypoints[-1] == pytest.approx(side_pull_stance(door))
    # The robot faces along the doorway, away from the hinge, so its arm points at the door, toward -y.
    assert side_pull_facing(door) == pytest.approx((1.0, 0.0))
    # The fingers, straight along the arm out SIDE_PULL_ARM, reach 2.5 cm into the lever's bar at its grip spot.
    grip_x, grip_y, _ = pull_grip_spot(door)
    x, y = side_pull_stance(door)
    assert x + ARM_FORWARD_OFFSET == pytest.approx(grip_x)
    assert y - ARM_SIDE_REACH - 0.3 + 0.025 == pytest.approx(grip_y)


def test_pull_door_blocks_unless_it_can_be_pulled_or_passed(
    door_world: tuple[FloorMap, DoorState], side_pull_world: tuple[FloorMap, DoorState]
) -> None:
    floor_map, door = door_world

    # Ajar, the leaf is neither shut, for the lever, nor open enough to pass, whichever side its hinge is on.
    side_floor_map, side_door = side_pull_world
    side_ajar = replace(side_door, latched=False, angle=math.radians(30))
    assert plan_route(side_floor_map, (side_ajar,), UPPER_ROOM, LOWER_ROOM) is None

    # Ajar, the leaf is neither shut, for the lever, nor open enough to pass.
    ajar = replace(door, latched=False, angle=math.radians(30))
    assert plan_route(floor_map, (ajar,), UPPER_ROOM, LOWER_ROOM) is None

    wide_open = replace(door, latched=False, angle=math.radians(85))
    route = plan_route(floor_map, (wide_open,), UPPER_ROOM, LOWER_ROOM)
    assert route.door_to_open is None and route.waypoints[-1] == LOWER_ROOM


def test_leaf_points_and_coordinates_match(door_world: tuple[FloorMap, DoorState]) -> None:
    _, door = door_world
    ajar = replace(door, latched=False, angle=math.radians(40))

    # The free edge's middle, on the hinge line, and a point 5 cm behind the leaf, 10 cm in from its edge.
    assert ajar.leaf_point(0.0, 0.0, 0.0) == pytest.approx(door.free_edge)
    x, y = ajar.leaf_point(0.1, -0.05)
    width = math.dist(door.hinge, door.free_edge)
    assert ajar.leaf_coords(x, y) == pytest.approx((width - 0.1, -0.05))
    # Open 40 degrees toward +y, the leaf's free edge has swung up from the hinge.
    _, edge_y = ajar.leaf_point(0.0, 0.0)
    assert edge_y - door.hinge[1] == pytest.approx(width * math.sin(math.radians(40)))


def test_door_left_partly_open_is_passed_through_the_gap_beside_its_leaf(
    door_world: tuple[FloorMap, DoorState],
) -> None:
    floor_map, door = door_world
    # Left 63° open, as the robot can leave it after pushing through off the doorway's middle: seen from the upper
    # room, the leaf's free edge stands well into the doorway.
    angle = math.radians(63)
    left_open = replace(door, latched=False, angle=angle)
    width = math.dist(door.hinge, door.free_edge)
    along = ((door.free_edge[0] - door.hinge[0]) / width, (door.free_edge[1] - door.hinge[1]) / width)
    push_x, push_y = door.opens_to
    leaf_end = (
        door.hinge[0] + width * (along[0] * math.cos(angle) + push_x * math.sin(angle)),
        door.hinge[1] + width * (along[1] * math.cos(angle) + push_y * math.sin(angle)),
    )

    route = plan_route(floor_map, (left_open,), UPPER_ROOM, LOWER_ROOM)

    assert route.door_to_open is None
    assert route.waypoints[-1] == LOWER_ROOM
    # Straight across the middle of the gap between the leaf's free edge and the doorway's far side.
    shift = width * math.cos(angle) / 2
    gap_x, gap_y = door.middle[0] + along[0] * shift, door.middle[1] + along[1] * shift
    before = (gap_x + push_x * PASSAGE_BEFORE, gap_y + push_y * PASSAGE_BEFORE)
    after = (gap_x - push_x * PASSAGE_AFTER, gap_y - push_y * PASSAGE_AFTER)
    at_before = next(index for index, point in enumerate(route.waypoints) if point == pytest.approx(before))
    assert route.waypoints[at_before + 1] == pytest.approx(after)
    # On the way up to the gap, the robot's side stays clear of the leaf, to within a cell of the map.
    for start, end in pairwise([UPPER_ROOM, *route.waypoints[: at_before + 1]]):
        for step in range(21):
            point = (start[0] + (end[0] - start[0]) * step / 20, start[1] + (end[1] - start[1]) * step / 20)
            clear = distance_to_segment(point, door.hinge, leaf_end)
            assert clear > BASE_HALF_WIDTH + PASS_SIDE_ROOM - floor_map.cell_size
