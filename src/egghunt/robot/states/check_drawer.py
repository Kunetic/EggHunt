"""Checks whether the drawer being opened is open, and far enough for the egg in it to be picked from above."""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

OPEN_SLACK = 0.05  # Meters short of all the way out, or of as far as the arm pulls, that still count as open.
# Meters the arm pulls a drawer out in one stroke, from gripping the handle to pulled in as far as it pulls a drawer
# (see SHUT_REACH_ROOM): a deep drawer, like a kitchen counter's, stays this far open, short of all the way out.
# Measured about 0.348.
DRAWER_PULL_REACH = 0.33
# Meters the egg's middle must lie out in front of the furniture for the hand to come down on it: the parts of
# the wrist above the gripper stick out about 6 cm past the grasp point, toward the drawer above, and more so with the
# hand sliding in over the egg, above it. At about 8 cm out, the gripper's body touched the drawer above.
EGG_OUT = 0.1


class CheckDrawer:
    """Tells whether the memory's drawer is open, and whether its egg can be reached."""

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "shut" for a drawer that isn't open, "open" for one open with the egg out far enough,
        or "too_deep" when the egg lies too far in for the hand to reach it."""

        drawer = world.find_drawer(memory.drawer_id)
        if drawer.opening < min(drawer.max_opening, DRAWER_PULL_REACH) - OPEN_SLACK:
            return "shut"

        x, y, _ = world.find(memory.egg_id).position
        return "open" if drawer.out_of_furniture(x, y) >= EGG_OUT else "too_deep"
