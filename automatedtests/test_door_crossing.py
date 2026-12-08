"""Tests for planning routes through doors: open a shut door from the push side, pass open ones, avoid pull doors.

The door rooms are two rooms, one above the other, with a door in the wall between them at y = 2.5,
from x = 2.7 to 3.6. The door is left-handed and opens into the upper room, so it's pushed open from below.
"""

import math
from dataclasses import replace
from pathlib import Path

import mujoco
import pytest

from egghunt.robot.control_loop import MAP_MARGIN
from egghunt.robot.door_crossing import lever_stance, plan_route
from egghunt.robot.stretch_geometry import STOWED_RADIUS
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


def test_open_door_is_driven_straight_through(door_world: tuple[FloorMap, DoorState]) -> None:
    floor_map, door = door_world
    ajar = replace(door, latched=False, angle=math.radians(30))

    route = plan_route(floor_map, (ajar,), LOWER_ROOM, UPPER_ROOM)

    assert route.door_to_open is None
    assert route.waypoints[-1] == UPPER_ROOM
    # Through the doorway's middle, from 0.6 m before it to 0.7 m past it.
    middle_x = (door.hinge[0] + door.free_edge[0]) / 2
    assert any(point == pytest.approx((middle_x, 2.55 + 0.7)) for point in route.waypoints)


def test_door_is_not_pulled_open(door_world: tuple[FloorMap, DoorState]) -> None:
    floor_map, door = door_world

    # The only way down leads through the door from the side it opens toward.
    assert plan_route(floor_map, (door,), UPPER_ROOM, LOWER_ROOM) is None

    ajar = replace(door, latched=False, angle=math.radians(30))
    assert plan_route(floor_map, (ajar,), UPPER_ROOM, LOWER_ROOM) is None

    wide_open = replace(door, latched=False, angle=math.radians(85))
    route = plan_route(floor_map, (wide_open,), UPPER_ROOM, LOWER_ROOM)
    assert route.door_to_open is None and route.waypoints[-1] == LOWER_ROOM
