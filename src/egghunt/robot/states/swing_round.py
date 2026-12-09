"""Turns the robot on the spot until it faces the way the door being pulled opens, its back to the doorway.

The hand is still behind the leaf as the turn starts. The wrist turns the fingers back to point straight ahead
(WRIST_TURNED) on the way, and the hand, swinging round with the robot, drags the leaf further open.
"""

import math

from egghunt.robot.base_driver import TURN_GAIN, angle_difference, limit
from egghunt.robot.door_pull import turn_wrist_toward
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import glide
from egghunt.robot.stretch_geometry import WRIST_TURNED
from egghunt.world.world_state import WorldState

FACING = math.radians(2)  # Radians off the way the door opens that count as facing it.


class SwingRound:
    """Turns on the spot, at a steady rate, to face the way the memory's door opens."""

    def __init__(self, turn_rate: float) -> None:
        """turn_rate is in radians per second."""

        self.turn_rate = turn_rate
        self.heading = 0.0
        self.last_time = 0.0

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        self.heading = world.robot.yaw
        self.last_time = world.time

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Turn on; report "done" once the robot faces the way the door opens."""

        seconds = world.time - self.last_time
        self.last_time = world.time
        robot = world.robot
        push_x, push_y = world.find_door(memory.door_id).opens_to
        facing = math.atan2(push_y, push_x)

        # The heading to turn to slides toward facing the way the door opens, the short way round.
        self.heading += glide(0.0, angle_difference(facing, self.heading), self.turn_rate * seconds)
        turn = limit(TURN_GAIN * angle_difference(self.heading, robot.yaw))
        memory.wheels = (-turn, turn)
        turn_wrist_toward(memory, WRIST_TURNED["wrist_yaw"], seconds)

        return "done" if abs(angle_difference(facing, robot.yaw)) < FACING else None
