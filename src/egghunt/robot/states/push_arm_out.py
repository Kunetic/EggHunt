"""Pushes a door wide open by extending the arm against the back of its leaf.

The robot stands with its back to the doorway, the arm reaching out toward the hinge's side, behind the leaf. The arm
slides out slowly until the door is open by an angle, then pushes a little further, until the leaf stops it.
"""

from egghunt.robot.base_driver import TURN_GAIN, angle_difference, limit
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import glide
from egghunt.robot.stretch_geometry import ARM_MAX
from egghunt.world.world_state import WorldState

STALLED = 1.0  # Seconds without the arm getting further out that count as stopped by the leaf.
MOVED = 0.002  # Meters the arm must get further out to count as moving.
TOO_LONG = 25.0  # Seconds the push may take.


class PushArmOut:
    """Holds the robot's heading and extends the arm, pushing the memory's door open."""

    def __init__(self, open_angle: float, further: float, speed: float) -> None:
        """open_angle is how far the door is to be open, in radians; further is how many meters the arm pushes on
        after that; speed is in meters per second."""

        self.open_angle = open_angle
        self.further = further
        self.speed = speed
        self.heading = 0.0
        self.started = 0.0
        self.last_time = 0.0
        self.goal = ARM_MAX
        self.open_enough = False  # Whether the door has been open by open_angle, so the arm pushes on just further.
        self.furthest = (0.0, 0.0)  # The arm's furthest extension so far, and when it got there.

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        self.heading = world.robot.yaw
        self.started = world.time
        self.last_time = world.time
        self.goal = ARM_MAX
        self.open_enough = False
        self.furthest = (world.robot.arm, world.time)

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Push; report "done" once the arm is out further past where the door was open enough, or the leaf stops
        it after that, or it's all the way out, or the push takes too long."""

        robot = world.robot
        turn = limit(TURN_GAIN * angle_difference(self.heading, robot.yaw))
        memory.wheels = (-turn, turn)

        if not self.open_enough and world.find_door(memory.door_id).angle >= self.open_angle:
            self.open_enough = True
            self.goal = min(memory.targets["arm"] + self.further, ARM_MAX)
        memory.targets["arm"] = glide(memory.targets["arm"], self.goal, self.speed * (world.time - self.last_time))
        self.last_time = world.time

        if robot.arm > self.furthest[0] + MOVED:
            self.furthest = (robot.arm, world.time)
        stalled = self.open_enough and world.time - self.furthest[1] > STALLED
        if stalled:
            memory.targets["arm"] = robot.arm
        if stalled or robot.arm >= self.goal - 0.005 or world.time - self.started > TOO_LONG:
            return "done"
        return None
