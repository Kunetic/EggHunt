"""Tests for planning routes through doors: open a shut door from the push side, pass open ones, avoid pull doors.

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
    lever_on_left,
    lever_stance,
    plan_route,
    press_spot,
)
from egghunt.robot.stretch_geometry import AHEAD_SIDE_REACH, FORWARD_LEFT_SIDE_REACH, STOWED_RADIUS
from egghunt.task.task_scene import load_task_scene
from egghunt.world.floor_map import FloorMap, build_floor_map
from egghunt.world.sim_reader import read_world_state
from egghunt.world.world_state import DoorState

DOOR_TASK = Path(__file__).parent / "data" / "door_rooms" / "tasks" / "door_task.json"
LOWER_ROOM = (1.0, 1.2)
UPPER_ROOM = (0.6, 3.3)


@pytest.fixture(scope="module")
def door_world() -> tuple[FloorMap, DoorState]:
    """The door rooms' floor map and their door, as the robot knows them at the start."""

    try:
        scene = load_task_scene(DOOR_TASK)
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


def test_door_is_not_pulled_open(door_world: tuple[FloorMap, DoorState]) -> None:
    floor_map, door = door_world

    # The only way down leads through the door from the side it opens toward.
    assert plan_route(floor_map, (door,), UPPER_ROOM, LOWER_ROOM) is None

    ajar = replace(door, latched=False, angle=math.radians(30))
    assert plan_route(floor_map, (ajar,), UPPER_ROOM, LOWER_ROOM) is None

    wide_open = replace(door, latched=False, angle=math.radians(85))
    route = plan_route(floor_map, (wide_open,), UPPER_ROOM, LOWER_ROOM)
    assert route.door_to_open is None and route.waypoints[-1] == LOWER_ROOM
