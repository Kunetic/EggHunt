"""Pushes the door being opened by rolling the whole robot into it, with the hand pointing at it.

The hand points at the door just ahead of the base, so the push leans the robot back onto the wide back of its
base, and hardly tips it. The push is off to one side of the base, which would turn it, so the wheels also steer
back toward the starting heading.
"""

import math

from egghunt.robot.base_driver import angle_difference, limit
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import NumberFn
from egghunt.world.world_state import WorldState

ROLL_WHEEL_SPEED = 2.0  # Wheel speed while pushing: about 3 cm/s.
HOLD_GAIN = 60.0  # Wheel speed per radian turned away from the starting heading.
MAX_ROLL = 0.4  # Meters rolled without the door opening far enough, after which it counts as stuck.


class RollDoorOpen:
    """Rolls toward the door until it's open far enough."""

    def __init__(self, until: NumberFn) -> None:
        """until gives how far open, in radians, the door is pushed; it's worked out when the state starts."""

        self.until = until
        self.angle = 0.0
        self.heading = 0.0
        self.start = (0.0, 0.0)

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        self.angle = self.until(memory, world)
        self.heading = world.robot.yaw
        self.start = (world.robot.x, world.robot.y)

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Roll on; report "open" once the door is open far enough, or "stuck" after rolling too far without that."""

        robot = world.robot
        if world.find_door(memory.door_id).angle >= self.angle:
            return "open"
        if math.dist(self.start, (robot.x, robot.y)) > MAX_ROLL:
            return "stuck"

        turn = HOLD_GAIN * angle_difference(self.heading, robot.yaw)
        memory.wheels = (limit(ROLL_WHEEL_SPEED - turn), limit(ROLL_WHEEL_SPEED + turn))

        return None
