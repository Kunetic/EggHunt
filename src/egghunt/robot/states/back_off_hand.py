"""Moves the hand away from a door's lever it has let go of, before lowering it below the lever.

Standing sideways to the door, the robot can't pull the hand much further in with the arm, which pulled the door open
by the lever already. So the hand also moves back along the lever, past its end, with the wheels: lowered there, the
hand can't come down on the lever.
"""

import math

from egghunt.robot.door_pull import steer_hand
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

THERE = 0.01  # Meters from the spot that count as there.
ARM_IN = 0.005  # Meters out; with the arm in this far, the hand can't come any nearer the robot.
TOO_LONG = 6.0  # Seconds the move may take.


class BackOffHand:
    """Steers the hand from where it is toward the robot, along the door's opening direction, and back along the
    robot's heading."""

    def __init__(self, toward_robot: float, back: float) -> None:
        """toward_robot and back are in meters."""

        self.toward_robot = toward_robot
        self.back = back
        self.spot = (0.0, 0.0)
        self.started = 0.0
        self.last_time = 0.0

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Work out the spot to steer the hand to, from where it is now."""

        door = world.find_door(memory.door_id)
        x, y, _ = world.robot.grasp_point
        yaw = world.robot.yaw
        self.spot = (
            x + door.opens_to[0] * self.toward_robot - math.cos(yaw) * self.back,
            y + door.opens_to[1] * self.toward_robot - math.sin(yaw) * self.back,
        )
        self.started = world.time
        self.last_time = world.time

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Steer the hand; report "done" once it's there, as far as the arm allows, or after TOO_LONG."""

        seconds = world.time - self.last_time
        self.last_time = world.time
        ahead, sideways = steer_hand(memory, world, self.spot, seconds)
        there = abs(ahead) < THERE and (abs(sideways) < THERE or world.robot.arm < ARM_IN)

        return "done" if there or world.time - self.started > TOO_LONG else None
