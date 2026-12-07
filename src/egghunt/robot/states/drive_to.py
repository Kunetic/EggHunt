"""Drives the robot to a spot on the floor, around walls and furniture.

It plans a path on the floor map, then drives it one straight stretch at a time:
it turns on the spot until it faces the next waypoint, then drives there, steering as it goes.
Without a floor map it drives straight to the spot.
"""

import math

from egghunt.robot.base_driver import angle_difference, drive_wheels, turn_wheels
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.path_planner import plan_path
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

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Work out where to go, and plan the way there."""

        x, y, _ = self.goal(memory, world)
        if world.floor_map is None:
            self.waypoints = [(x, y)]
        else:
            self.waypoints = plan_path(world.floor_map, (world.robot.x, world.robot.y), (x, y)) or []

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Turn toward the next waypoint or drive to it; report "done" at the last one, or "failed" without a way."""

        if not self.waypoints:
            return "failed"

        robot = world.robot
        target = self.waypoints[0]
        close = ARRIVED if len(self.waypoints) == 1 else PASSED
        if math.hypot(target[0] - robot.x, target[1] - robot.y) < close:
            self.waypoints.pop(0)
            return None if self.waypoints else "done"

        heading = math.atan2(target[1] - robot.y, target[0] - robot.x)
        if abs(angle_difference(heading, robot.yaw)) > TURN_FIRST:
            memory.wheels = turn_wheels(robot, heading)
        else:
            memory.wheels = drive_wheels(robot, target)

        return None
