"""Pulls a door further open by its leaf's free edge, the hand hooked behind the leaf, while the robot turns.

The robot turns counterclockwise, seen from above, at a steady rate, and the wheels and the arm keep the hand on the
hook spot of the leaf a little further open than it is, so the hand keeps pulling. Backing up while turning, the
robot swings round toward the doorway's side the free edge is on, where it ends up to drive through.
"""

import math

from egghunt.robot.base_driver import TURN_GAIN, angle_difference, limit
from egghunt.robot.door_pull import curl_yaw, hook_spot, is_behind_leaf, steer_hand, turn_wrist_toward
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

PULL_LEAD = math.radians(5)  # How much further open than it is the hand pulls the leaf to.
PULL_PRESS = 0.012  # Meters nearer the back face than the hook spot the hand aims for, so the fingers press on it.
TOO_LONG = 40.0  # Seconds the pull may take.


class PullDoorEdge:
    """Pulls the memory's door by its edge while turning, until the robot has turned so far."""

    def __init__(self, turn_rate: float, turn: float) -> None:
        """turn_rate is in radians per second, counterclockwise; turn is how far to turn, in radians."""

        self.turn_rate = turn_rate
        self.turn = turn
        self.started = 0.0
        self.last_time = 0.0
        self.start_yaw = 0.0

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        self.started = world.time
        self.last_time = world.time
        self.start_yaw = world.robot.yaw

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Turn and pull; report "done" once the robot has turned so far, or the hand has come off the leaf, which
        happens once the door is about as open as the arm can pull it, and "stuck" when it takes too long."""

        seconds = world.time - self.last_time
        self.last_time = world.time
        robot = world.robot
        door = world.find_door(memory.door_id)

        heading = self.start_yaw + min(self.turn_rate * (world.time - self.started), self.turn)
        turn = limit(TURN_GAIN * angle_difference(heading, robot.yaw))
        steer_hand(memory, world, hook_spot(door, PULL_PRESS, door.angle + PULL_LEAD), seconds, turn)
        turn_wrist_toward(memory, curl_yaw(door, robot.yaw), seconds)

        turned = abs(angle_difference(robot.yaw, self.start_yaw)) >= self.turn
        if turned or not is_behind_leaf(door, *robot.grasp_point[:2]):
            return "done"
        return "stuck" if world.time - self.started > TOO_LONG else None
