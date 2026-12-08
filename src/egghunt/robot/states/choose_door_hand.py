"""Chooses how the robot points its hand at the door it's opening: ahead, or forward and to the left.

See door_crossing.lever_stance: the robot faces the door, and its arm only reaches out to its right.
"""

from egghunt.robot.door_crossing import lever_on_left
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState


class ChooseDoorHand:
    """Tells which side of the doorway the memory's door has its lever on."""

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "left" when the lever lies on the robot's left, or "right"."""

        return "left" if lever_on_left(world.find_door(memory.door_id)) else "right"
