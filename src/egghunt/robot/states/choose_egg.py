"""Picks the next egg to fetch, or reports that none are left."""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState


class ChooseEgg:
    """Takes the next egg from the list, with the direction to reach toward it."""

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "found" with the egg in memory, or, with no eggs left, "none_left", or "gave_up" when the robot
        gave up on one of them."""

        if not memory.eggs_left:
            return "gave_up" if memory.gave_up else "none_left"

        memory.egg_id = memory.eggs_left.pop(0)
        memory.approach = memory.approaches[memory.egg_id]

        return "found"
