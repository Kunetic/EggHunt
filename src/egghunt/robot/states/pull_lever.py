"""Pulls a door a little open by its lever, held pressed down in the hand, by moving the hand away from the door.

The hand is steered a little behind the lever, so it's always pulling. Facing the door, the wheels pull, the hand
steered behind the lever along the robot's heading, and the arm follows the lever sideways as it swings along its arc
toward the hinge. Standing sideways to the door, the arm pulls, pulling in, the hand steered behind the lever along
the leaf's normal, the way the lever moves as the leaf swings open; the wheels follow the lever toward the hinge.
"""

import math

from egghunt.robot.base_driver import TURN_GAIN, angle_difference, limit
from egghunt.robot.door_pull import steer_hand
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import NumberFn, PointFn
from egghunt.world.world_state import WorldState

PULL_LEAD = 0.06  # Meters behind the lever the hand is steered to, so it keeps pulling.
ARM_USED_UP = 0.03  # Meters out; the arm can't follow the lever much further in than this.
TOO_LONG = 60.0  # Seconds the pull may take.


class PullLever:
    """Backs the robot up with the hand on a spot on the lever, until the door is open by an angle."""

    def __init__(
        self,
        spot: PointFn,
        until: NumberFn,
        arm_keep: float = ARM_USED_UP,
        along_leaf_normal: bool = False,
        lead: float = PULL_LEAD,
        hold_heading: bool = False,
        as_held: bool = False,
    ) -> None:
        """spot gives where the grasp point holds the lever; until gives the door angle to pull it to, in radians;
        the pull stops, too, once the arm is in to arm_keep meters out. along_leaf_normal steers the hand behind the
        lever along the leaf's normal, for pulling with the arm, instead of along the robot's heading. lead is how
        many meters behind the lever the hand is steered to. hold_heading makes the wheels keep the robot facing
        the way it faced at the start, against the arm's pull on the base. as_held keeps the hand where it holds the
        lever at the start, relative to the spot, rather than on the spot: the spot then only tells how the lever
        moves as the leaf swings, so a hand off the spot, on a turned lever, isn't pulled along the bar."""

        self.spot = spot
        self.until = until
        self.arm_keep = arm_keep
        self.along_leaf_normal = along_leaf_normal
        self.lead = lead
        self.hold_heading = hold_heading
        self.as_held = as_held
        self.heading = 0.0
        self.offset = (0.0, 0.0)
        self.started = 0.0
        self.last_time = 0.0

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        self.heading = world.robot.yaw
        self.offset = (0.0, 0.0)
        if self.as_held:
            x, y, _ = self.spot(memory, world)
            grasp_x, grasp_y, _ = world.robot.grasp_point
            self.offset = (grasp_x - x, grasp_y - y)
        self.started = world.time
        self.last_time = world.time

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Pull; report "open" once the door is open far enough or the arm is in to arm_keep, "stuck" when it takes
        too long."""

        seconds = world.time - self.last_time
        self.last_time = world.time
        door = world.find_door(memory.door_id)
        x, y, _ = self.spot(memory, world)
        x, y = x + self.offset[0], y + self.offset[1]
        if self.along_leaf_normal:
            _, (back_x, back_y) = door.leaf_directions(door.angle)
        else:
            back_x, back_y = -math.cos(world.robot.yaw), -math.sin(world.robot.yaw)
        turn = limit(TURN_GAIN * angle_difference(self.heading, world.robot.yaw)) if self.hold_heading else 0.0
        steer_hand(memory, world, (x + back_x * self.lead, y + back_y * self.lead), seconds, turn)

        if door.angle >= self.until(memory, world) or world.robot.arm < self.arm_keep:
            return "open"
        return "stuck" if world.time - self.started > TOO_LONG else None
