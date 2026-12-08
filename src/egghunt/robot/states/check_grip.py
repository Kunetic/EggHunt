"""Checks, right after the gripper closes, that the egg really is in the hand."""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState


class CheckGrip:
    """Reports whether the egg being fetched sits between the fingertips."""

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "holding" when the egg is in the hand, or "empty" when the grip missed it."""

        return "holding" if world.robot.holding == memory.egg_id else "empty"
