"""Presses a door's lever down with the hand until the latch lets go.

The lift is soft: it pushes harder the further it's held above its target. So the target goes well below the lever,
and the state ends as soon as the door is unlatched, with the lift still pressing; the next state pushes the door
while the lever stays down. If the hand gets all the way down and the door is still latched, it missed the lever.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.move_lift import MoveLift
from egghunt.world.world_state import WorldState


class PressLever(MoveLift):
    """Lowers the hand toward a height under the lever, and watches the memory's door."""

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Report "unlatched" once the door's latch lets go, or "missed" when the lift got down without that."""

        if not world.find_door(memory.door_id).latched:
            return "unlatched"

        return "missed" if super().update(memory, world) == "done" else None
