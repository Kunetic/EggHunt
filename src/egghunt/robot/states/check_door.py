"""Checks that the door being opened really swung open, so a door that won't open ends the hunt instead of a loop."""

import math

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

OPENED = math.radians(10)  # A door open at least this far counts as opened.


class CheckDoor:
    """Tells whether the memory's door is open now."""

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "open" when the door has swung open, or "stuck" when it hasn't."""

        return "open" if world.find_door(memory.door_id).angle >= OPENED else "stuck"
