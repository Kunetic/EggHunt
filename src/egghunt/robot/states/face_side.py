"""Turns the robot on the spot so its arm points in the reach direction.

The arm reaches out to the robot's right, so the robot faces 90 degrees to the left of that direction.
"""

import math

from egghunt.robot.base_driver import angle_difference, turn_wheels
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

SIDE_TOLERANCE = math.radians(0.5)


class FaceSide:
    """Turns until the arm points along the memory's reach direction."""

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Turn toward the heading, and report "done" once it's reached."""

        heading = math.atan2(memory.approach[0], -memory.approach[1])
        memory.wheels = turn_wheels(world.robot, heading)

        return "done" if abs(angle_difference(heading, world.robot.yaw)) < SIDE_TOLERANCE else None
