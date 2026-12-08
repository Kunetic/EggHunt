"""Presses a door's lever down with the hand until the latch lets go.

The lift is soft: it pushes harder the further its target lies below where it is. Pressing on the lever,
out at the end of the arm, also pries the robot's base up on that side, so the press must stay gentle:
the target is never more than PRESS_LEAD below the lift. Once the latch lets go, the target comes up to HOLD_LEAD
below the lift, so the hand presses the lever no further than it must, but keeps it down while the next state
pushes the door open: let go of, the lever springs back up and the latch catches again before the door has moved.
If the hand gets all the way down and the door is still latched, it missed the lever.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.move_lift import MoveLift
from egghunt.world.world_state import WorldState

# Meters the lift's target may run below the lift while pressing: about 16 N on the lever, a little more than it takes
# to pull the latch. Pressing harder bends the fingers, and the hand slips off the lever.
PRESS_LEAD = 0.04
HOLD_LEAD = 0.03  # Meters below the lift the target stays at once the latch has let go: about 12 N on the lever.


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
