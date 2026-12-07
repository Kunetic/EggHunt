"""Moves the lift so the grasp point ends up at a height."""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.stand_still import StillWatcher
from egghunt.robot.states.targets import NumberFn
from egghunt.robot.stretch_geometry import GRASP_ABOVE_LIFT
from egghunt.world.world_state import WorldState


class MoveLift:
    """Sets the lift's target once, when the state starts, and waits until the lift gets there."""

    def __init__(self, height: NumberFn) -> None:
        """height gives the grasp point's height in meters above the floor, with the wrist straight."""

        self.height = height
        self.watcher = StillWatcher()

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Work out the lift's target."""

        memory.targets["lift"] = self.height(memory, world) - GRASP_ABOVE_LIFT
        self.watcher = StillWatcher()

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Report "done" once the lift has reached its target and stopped."""

        return "done" if self.watcher.has_arrived(world.robot.lift, memory.targets["lift"]) else None
