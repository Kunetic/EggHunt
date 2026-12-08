"""Presses a door's lever down with the hand until the latch lets go.

The lift is soft: it pushes harder the further its target lies below where it is. Pressing on the lever,
out at the end of the arm, also pries the robot's base up on that side, so the press must stay gentle:
the target is never more than PRESS_LEAD below the lift. Once the latch lets go, the target eases up to
HOLD_LEAD below the lift, which keeps the lever down while the next state pushes the door open.
If the hand gets all the way down and the door is still latched, it missed the lever.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.move_lift import MoveLift
from egghunt.world.world_state import WorldState

PRESS_LEAD = 0.08  # Meters the lift's target may run below the lift while pressing: about 32 N on the lever.
HOLD_LEAD = 0.03  # Meters below the lift the target stays at once the latch has let go.


class PressLever(MoveLift):
    """Lowers the hand toward a height under the lever, and watches the memory's door."""

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Report "unlatched" once the door's latch lets go, or "missed" when the lift got down without that."""

        lift = world.robot.lift
        if not world.find_door(memory.door_id).latched:
            memory.targets["lift"] = lift - HOLD_LEAD
            return "unlatched"

        arrived = super().update(memory, world) == "done"
        memory.targets["lift"] = max(memory.targets["lift"], lift - PRESS_LEAD)

        return "missed" if arrived else None
