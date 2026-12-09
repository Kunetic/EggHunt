"""Chooses how the robot pulls the door it's opening: facing it, or standing sideways to it.

See door_crossing.parking_for_pull: the arm reaches out to the robot's right only, so with the hinge on the robot's
left it faces the door, and with the hinge on its right it stands sideways to the door, its arm pointing at it.
"""

from egghunt.robot.door_crossing import hinge_on_left
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState


class ChoosePullSide:
    """Tells which side of the doorway the memory's door has its hinge on, seen from the side it's pulled from."""

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "left" when the hinge lies on the robot's left as it faces the door, or "right"."""

        return "left" if hinge_on_left(world.find_door(memory.door_id)) else "right"
