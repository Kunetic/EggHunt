"""Drives the robot to a spot on the floor, around walls and furniture, and through doors.

It plans a route on the floor map (see door_crossing.py), then drives it one straight stretch at a time:
it turns on the spot until it faces the next waypoint, then drives there, steering as it goes.
Without a floor map it drives straight to the spot.

When a shut door is in the way, the route ends in front of it, and the state reports "door" there, or "pull_door"
for a door to pull open from the side it opens toward, with the door in the memory, and the reach direction set so
that the robot faces the door, or, for a pull door hinged on the robot's right, so that the arm points at it (see
door_crossing.side_pull_stance). After the door is open, the flow
comes back here: the state then takes up its own reach direction again and plans on from where the robot is.
"""

import math

from egghunt.robot.base_driver import angle_difference, drive_wheels, turn_wheels
from egghunt.robot.door_crossing import hinge_on_left, plan_route
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import PointFn
from egghunt.world.world_state import WorldState

ARRIVED = 0.03  # Meters from the goal that count as there.
# Meters from a door's stance that count as there: the hand is to come out right beside the lever with the arm pulled
# in, and the robot can't shift sideways once it faces the door.
DOOR_ARRIVED = 0.01
PASSED = 0.1  # Meters from a waypoint on the way that count as passed.
TURN_FIRST = math.radians(20)  # Turn on the spot before driving when the goal is further off to the side.


class DriveTo:
    """Drives to the spot a point function gives, worked out once when the state starts."""

    def __init__(self, goal: PointFn) -> None:
        self.goal = goal
        self.waypoints: list[tuple[float, float]] = []
        # The outcome at the last waypoint: "done", or "door" or "pull_door" when a door is to be opened there.
        self.arrival = "done"

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Work out where to go, and plan the way there; a shut door in the way becomes the place to go first."""

        if memory.door_id is not None:
            memory.approach = memory.approach_before_door
            memory.door_id = None

        x, y, _ = self.goal(memory, world)
        self.arrival = "done"
        if world.floor_map is None:
            self.waypoints = [(x, y)]
            return

        route = plan_route(world.floor_map, world.doors, (world.robot.x, world.robot.y), (x, y))
        self.waypoints = route.waypoints if route else []
        if route and route.door_to_open:
            memory.door_id = route.door_to_open.id
            memory.approach_before_door = memory.approach
            # The arm reaches out to the robot's right, so facing the door means reaching to the right of the way it
            # faces: the way the door opens when pushing it, the other way when pulling it. Pulling a door hinged on
            # the right, the robot stands sideways to it, the arm reaching at the door.
            door = route.door_to_open
            push_x, push_y = door.opens_to
            if not route.pulling:
                memory.approach = (push_y, -push_x)
            elif hinge_on_left(door):
                memory.approach = (-push_y, push_x)
            else:
                memory.approach = (-push_x, -push_y)
            self.arrival = "pull_door" if route.pulling else "door"

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Turn toward the next waypoint or drive to it; report the arrival outcome at the last one,
        or "failed" without a way."""

        if not self.waypoints:
            return "failed"

        robot = world.robot
        target = self.waypoints[0]
        last = ARRIVED if self.arrival == "done" else DOOR_ARRIVED
        close = last if len(self.waypoints) == 1 else PASSED
        if math.hypot(target[0] - robot.x, target[1] - robot.y) < close:
            self.waypoints.pop(0)
            return None if self.waypoints else self.arrival

        heading = math.atan2(target[1] - robot.y, target[0] - robot.x)
        if abs(angle_difference(heading, robot.yaw)) > TURN_FIRST:
            memory.wheels = turn_wheels(robot, heading)
        else:
            memory.wheels = drive_wheels(robot, target)

        return None
