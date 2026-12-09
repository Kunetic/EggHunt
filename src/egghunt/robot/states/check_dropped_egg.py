"""Decides what to do with an egg that slipped out of the hand or was missed: try again, or give up.

The robot picks eggs up from a surface, like a table, and from the floor, but only an egg that lay on the floor to
begin with: an egg that fell to the floor counts as lost. An egg that fell into the robot's basket counts as
fetched.
The world state doesn't know about furniture, so the egg's height tells where it lies:
high enough above the floor means it's up on something.
"""

from egghunt.prefabs.robot_basket import is_inside_robot_basket
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

SURFACE_MIN_HEIGHT = 0.3  # Meters; an egg higher than this lies on a surface, not on the floor.
MAX_ATTEMPTS = 3  # Tries per egg before giving up, so a grip that keeps failing can't loop forever.


class CheckDroppedEgg:
    """Counts the failed try, and tells whether the egg can be picked up again.

    For a new try it sets the reach direction back to the egg's, because opening
    a door on the way may have changed it.
    """

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "on_surface" when the egg can be fetched again, "in_robot_basket" when it lies in the robot's
        basket, or "lost" when it can't be fetched."""

        robot = world.robot
        egg = world.find(memory.egg_id).position
        if is_inside_robot_basket(egg, robot.basket_floor, robot.yaw):
            return "in_robot_basket"

        memory.failed_attempts[memory.egg_id] = memory.failed_attempts.get(memory.egg_id, 0) + 1
        too_many_tries = memory.failed_attempts[memory.egg_id] >= MAX_ATTEMPTS
        on_floor = egg[2] < SURFACE_MIN_HEIGHT and memory.egg_id not in memory.on_floor

        if too_many_tries or on_floor:
            return "lost"

        memory.approach = memory.approaches[memory.egg_id]

        return "on_surface"
