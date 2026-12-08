"""Decides what to do with an egg that slipped out of the hand or was missed: try again, or give up.

The robot can only pick eggs up from a surface, like a table, not from the floor.
The world state doesn't know about furniture, so the egg's height tells where it lies:
high enough above the floor means it's up on something.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

SURFACE_MIN_HEIGHT = 0.3  # Meters; an egg higher than this lies on a surface, not on the floor.
MAX_ATTEMPTS = 3  # Tries per egg before giving up, so a grip that keeps failing can't loop forever.


class CheckDroppedEgg:
    """Counts the failed try, and tells whether the egg can be picked up again.

    For a new try it sets the reach direction back to the egg's, because driving
    toward the basket may have changed it.
    """

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "on_surface" when the egg can be fetched again, or "lost" when it can't."""

        memory.failed_attempts[memory.egg_id] = memory.failed_attempts.get(memory.egg_id, 0) + 1
        too_many_tries = memory.failed_attempts[memory.egg_id] >= MAX_ATTEMPTS
        on_floor = world.find(memory.egg_id).position[2] < SURFACE_MIN_HEIGHT

        if too_many_tries or on_floor:
            return "lost"

        memory.approach = memory.approaches[memory.egg_id]

        return "on_surface"
