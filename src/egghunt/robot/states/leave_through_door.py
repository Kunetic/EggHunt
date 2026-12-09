"""Leaves a door the robot has pulled wide open, through its doorway, moving and turning at the same time.

The robot stands close to the wall on the side the door was pulled from, facing it. It backs away from the wall while
turning toward a spot out in front of the doorway's middle, then drives there and on through the doorway, steering as
it goes, without stopping to turn on the spot.
"""

import math

from egghunt.robot.base_driver import TURN_GAIN, angle_difference, drive_wheels, limit
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import beyond_door
from egghunt.world.world_state import WorldState

IN_FRONT = 0.6  # Meters out from the doorway's middle, on the side the door was pulled from, the robot heads for.
ALIGNED = math.radians(20)  # Facing the spot in front of the doorway this nearly, the robot stops backing up.
WALL_CLEAR = 0.5  # Meters out from the wall the robot backs to, at least, before driving forward.
# Meters further out than WALL_CLEAR up to which the robot keeps backing even once it's turned far enough.
BACK_MARGIN = 0.1
REVERSE_SPEED = 2.0  # Wheel speed backing up.
PASS_WITHIN = 0.25  # Meters from the spot in front of the doorway at which the robot heads on through the doorway.
THERE = 0.05  # Meters from the spot past the doorway that count as there.


class LeaveThroughDoor:
    """Backs up while turning toward the spot in front of the doorway, then drives on through the doorway."""

    def __init__(self) -> None:
        self.backing = True
        self.passed_in_front = False

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        self.backing = True
        self.passed_in_front = False

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Drive the wheels; report "done" once past the doorway."""

        robot = world.robot
        door = world.find_door(memory.door_id)
        middle_x, middle_y = door.middle
        in_front = (middle_x + door.opens_to[0] * IN_FRONT, middle_y + door.opens_to[1] * IN_FRONT)
        beyond = beyond_door(memory, world)[:2]

        if self.backing:
            error = angle_difference(math.atan2(in_front[1] - robot.y, in_front[0] - robot.x), robot.yaw)
            out = (robot.x - door.hinge[0]) * door.opens_to[0] + (robot.y - door.hinge[1]) * door.opens_to[1]
            if abs(error) < ALIGNED and out > WALL_CLEAR:
                self.backing = False
            else:
                turn = limit(TURN_GAIN * error)
                back = -REVERSE_SPEED if out < WALL_CLEAR + BACK_MARGIN or abs(error) > ALIGNED else 0.0
                memory.wheels = (limit(back - turn), limit(back + turn))
                return None

        if not self.passed_in_front and math.dist((robot.x, robot.y), in_front) < PASS_WITHIN:
            self.passed_in_front = True
        if self.passed_in_front and math.dist((robot.x, robot.y), beyond) < THERE:
            return "done"
        memory.wheels = drive_wheels(robot, beyond if self.passed_in_front else in_front)

        return None
