"""Sets the lift's target to where the lift is, so a move that follows starts from there at once.

Pressing a door's lever down in the hand, the lift's target lies below the lift, which the lever's spring holds up.
A rise that slides the target up from there would leave the lift where it is for a moment, while the wrist already
rolls back with the lever, and the fingers would twist off the lever's bar.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState


class SettleLift:
    """Moves the lift's target to the lift, in one step."""

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Set the target; report "done"."""

        memory.targets["lift"] = world.robot.lift

        return "done"
