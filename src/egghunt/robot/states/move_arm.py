"""Extends or pulls in the telescopic arm, at a steady, gentle speed.

The arm's motor would shoot to a new target at about 0.7 m/s. Instead the target
slides toward the goal at ARM_SPEED (or a speed of its own), and the state then waits for the arm to settle.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.stand_still import StillWatcher
from egghunt.robot.states.targets import NumberFn, glide
from egghunt.robot.stretch_geometry import ARM_SPEED
from egghunt.world.world_state import WorldState


class MoveArm:
    """Works out the arm's goal once, when the state starts, slides the target there and waits for the arm."""

    def __init__(self, extension: NumberFn, speed: float = ARM_SPEED) -> None:
        """extension gives how far the arm should be extended, in meters; speed is in meters per second."""

        self.extension = extension
        self.speed = speed
        self.goal = 0.0
        self.last_time = 0.0
        self.watcher = StillWatcher()

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Work out the arm's goal."""

        self.goal = self.extension(memory, world)
        self.last_time = world.time
        self.watcher = StillWatcher()

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Slide the target toward the goal; report "done" once the arm has reached the goal and stopped."""

        step = self.speed * (world.time - self.last_time)
        self.last_time = world.time
        memory.targets["arm"] = glide(memory.targets["arm"], self.goal, step)

        return "done" if self.watcher.has_arrived(world.robot.arm, self.goal) else None
