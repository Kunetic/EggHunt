"""Picks where the robot starts in a generated apartment: just inside the front door, facing into the apartment.

The apartment is built in MuJoCo with its furniture and the robot's floor map read from it (see door_access.py),
so the start is a spot the robot fits on, in the open stretch of floor that reaches most of the apartment. Of
those spots, it takes the one nearest a point a little way in from the front door, in the front door's room.
"""

import math

import numpy as np

from egghunt.robot.door_access import Floor, read_floor
from egghunt.robot.furniture_access import home_stretch, in_room, stepped
from scene_toolkit.generation.apartment_generator import GeneratedApartment
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.task.task_file import RobotStart

Point = tuple[float, float]
START_INSIDE = 1.2  # Meters in from the front doorway's middle where the robot would best start.
STEP_TO_ROOM = 0.3  # Meters off the doorway to tell which side of it is inside.


def pick_robot_start(apartment: GeneratedApartment, catalog: PrefabCatalog) -> RobotStart:
    """Return where the robot starts and which way it faces, or raise a ValueError when it fits nowhere."""

    floor = read_floor(apartment.layout, catalog)
    home = home_stretch(floor, apartment.rooms)
    door = floor.doors[apartment.front_door]

    # The front door's room is on one side of its doorway; the robot faces into it, away from the door.
    room = next(
        (
            (room, sign)
            for room in apartment.rooms
            for sign in (-1, 1)
            if in_room(stepped(door.middle, door.opens_to, sign * STEP_TO_ROOM), room)
        ),
        None,
    )
    if room is None:
        raise ValueError(f"Seed {apartment.seed}: no room behind the front door {apartment.front_door}")
    room, sign = room
    inward = (sign * door.opens_to[0], sign * door.opens_to[1])
    target = stepped(door.middle, inward, START_INSIDE)

    spot = nearest_home_spot(floor, home, target, lambda point: in_room(point, room))
    # Door leaves aren't on the floor map, so the floor outside the front door joins the home stretch: stay in.
    spot = spot or nearest_home_spot(
        floor, home, target, lambda point: any(in_room(point, other) for other in apartment.rooms)
    )
    if spot is None:
        raise ValueError(f"Seed {apartment.seed}: the robot fits nowhere in the apartment")

    return RobotStart(round(spot[0], 2), round(spot[1], 2), float(round(math.degrees(math.atan2(*inward[::-1])))))


def nearest_home_spot(floor: Floor, home: int, target: Point, allowed) -> Point | None:
    """Return the middle of the home stretch's cell nearest the target among those allowed, or None."""

    rows, columns = np.nonzero(floor.regions == home)
    spots = [floor.floor_map.center_of(int(row), int(column)) for row, column in zip(rows, columns)]
    spots = [spot for spot in spots if allowed(spot)]

    return min(spots, key=lambda spot: math.dist(spot, target)) if spots else None
