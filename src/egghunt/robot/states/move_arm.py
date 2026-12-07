"""Extends or pulls in the telescopic arm."""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.stand_still import StillWatcher
from egghunt.robot.states.targets import NumberFn
from egghunt.world.world_state import WorldState


class MoveArm:
    """Sets the arm's target once, when the state starts, and waits until the arm gets there."""

    def __init__(self, extension: NumberFn) -> None:
        """extension gives how far the arm should be extended, in meters."""

        self.extension = extension
        self.watcher = StillWatcher()

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Work out the arm's target."""

        memory.targets["arm"] = self.extension(memory, world)
        self.watcher = StillWatcher()

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Report "done" once the arm has reached its target and stopped."""

        return "done" if self.watcher.has_arrived(world.robot.arm, memory.targets["arm"]) else None
