"""Gives up on the egg being fetched: the robot goes on with the others, and the hunt fails in the end."""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState


class GiveUp:
    """Notes that the robot gave up on an egg."""

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        memory.gave_up = True

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "done"."""

        return "done"
