"""Sweeps a door's leaf further open with the arm, turning the robot clockwise on the spot until it faces the door.

The robot stands sideways to the door, its arm pointing at the doorway and the hand behind the leaf, the fingers
square to the arm (see pull_edge_with_arm). Turning clockwise swings the arm toward the hinge's side, so the hand
pushes the leaf's back face on open. The arm keeps the hand on the leaf as it swings, steered to where the leaf would
be a little further open, so it keeps pushing; the wheels only turn.
"""

import math

from egghunt.robot.base_driver import TURN_GAIN, angle_difference, limit
from egghunt.robot.door_pull import LEAF_THICKNESS, steer_hand, turn_wrist_toward
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

FACING = math.radians(2)  # Within this of facing the door, the sweep is over.
WIDE_OPEN = math.radians(88)  # Open this far, the door is as open as it goes, and the sweep is over too.
# Radians further open than the leaf is that the hand is steered to: so it keeps pushing, not just following.
LEAD = math.radians(5)


class SweepLeafOpen:
    """Turns clockwise on the spot at a rate, the hand held on the leaf's back face some distance in from its edge,
    until the robot faces the door."""

    def __init__(self, turn_rate: float, from_edge: float, behind: float, wrist_yaw: float) -> None:
        """turn_rate is in radians per second; from_edge in meters in from the free edge the hand pushes at; behind
        in meters behind the leaf's back face the grasp point is steered to; wrist_yaw is the fingers' yaw."""

        self.turn_rate = turn_rate
        self.from_edge = from_edge
        self.behind = behind
        self.wrist_yaw = wrist_yaw
        self.heading = 0.0
        self.last_time = 0.0

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Start turning from where the robot faces."""

        self.heading = world.robot.yaw
        self.last_time = world.time

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Turn on and push the leaf; report "done" once facing the door or with the door wide open."""

        seconds = world.time - self.last_time
        self.last_time = world.time
        door = world.find_door(memory.door_id)
        robot = world.robot
        facing = math.atan2(-door.opens_to[1], -door.opens_to[0])
        # Clockwise: the heading falls, by no more than is left to face the door.
        self.heading -= min(self.turn_rate * seconds, max(0.0, -angle_difference(facing, self.heading)))
        turn = limit(TURN_GAIN * angle_difference(self.heading, robot.yaw))

        target = door.leaf_point(self.from_edge, -LEAF_THICKNESS - self.behind, door.angle + LEAD)
        steer_hand(memory, world, target, seconds)
        memory.wheels = (-turn, turn)
        turn_wrist_toward(memory, self.wrist_yaw, seconds)

        facing_door = abs(angle_difference(facing, robot.yaw)) < FACING

        return "done" if facing_door or door.angle > WIDE_OPEN else None
