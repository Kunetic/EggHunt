"""Drives the robot to a spot on the floor, around walls and furniture, and through doors.

It plans a route on the floor map (see door_crossing.py), then drives it one straight stretch at a time:
it turns on the spot until it faces the next waypoint, then drives there, steering as it goes.
Without a floor map it drives straight to the spot.

When a shut door is in the way, the route ends beside its lever, and the state reports "door" there,
with the door and the direction to reach in for it in the memory. After the door is open, the flow
comes back here: the state then takes up its own reach direction again and plans on from where the robot is.
"""

import math

from egghunt.robot.base_driver import angle_difference, drive_wheels, turn_wheels
from egghunt.robot.door_crossing import plan_route
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import PointFn
from egghunt.world.world_state import WorldState

ARRIVED = 0.03  # Meters from the goal that count as there.
PASSED = 0.1  # Meters from a waypoint on the way that count as passed.
TURN_FIRST = math.radians(20)  # Turn on the spot before driving when the goal is further off to the side.


class DriveTo:
    """Drives to the spot a point function gives, worked out once when the state starts."""

    def __init__(self, goal: PointFn) -> None:
        self.goal = goal
        self.waypoints: list[tuple[float, float]] = []
        self.arrival = "done"  # The outcome at the last waypoint: "done", or "door" when a door is to be opened there.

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
            memory.approach = route.door_to_open.opens_to
            self.arrival = "door"

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Turn toward the next waypoint or drive to it; report the arrival outcome at the last one,
        or "failed" without a way."""

        if not self.waypoints:
            return "failed"

        robot = world.robot
        target = self.waypoints[0]
        close = ARRIVED if len(self.waypoints) == 1 else PASSED
        if math.hypot(target[0] - robot.x, target[1] - robot.y) < close:
            self.waypoints.pop(0)
            return None if self.waypoints else self.arrival

        heading = math.atan2(target[1] - robot.y, target[0] - robot.x)
        if abs(angle_difference(heading, robot.yaw)) > TURN_FIRST:
            memory.wheels = turn_wheels(robot, heading)
        else:
            memory.wheels = drive_wheels(robot, target)

        return None
