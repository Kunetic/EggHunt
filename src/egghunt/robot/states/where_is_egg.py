"""Tells where the egg being fetched lies: up on something, or in a drawer, and then whether the robot can start
on that drawer right where it stands."""

import math

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import PointFn
from egghunt.world.world_state import WorldState

NEAR_STANCE = 0.3  # Meters from the drawer's stance that count as standing at the drawer already.


class WhereIsEgg:
    """Sets the drawer and the reach direction for an egg in a drawer, and reports where the egg is.

    The robot reaches into a drawer from its front. An open drawer with the robot already beside it,
    like after an egg slipped from the hand, is worked on from where the robot stands: driving there
    would turn the robot on the spot, and its body would sweep into the drawer.
    """

    def __init__(self, drawer_stance: PointFn) -> None:
        """drawer_stance gives where the robot parks to work on the memory's drawer."""

        self.drawer_stance = drawer_stance

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "on_top" for an egg up on something, "in_drawer" for one in a drawer to drive to,
        or "beside_open_drawer" for one in an open drawer the robot stands at already."""

        memory.drawer_id = memory.drawers.get(memory.egg_id)
        if memory.drawer_id is None:
            return "on_top"

        drawer = world.find_drawer(memory.drawer_id)
        memory.approach = (-drawer.pull[0], -drawer.pull[1])
        x, y, _ = self.drawer_stance(memory, world)
        near = math.hypot(x - world.robot.x, y - world.robot.y) < NEAR_STANCE

        return "beside_open_drawer" if near and drawer.opening > 0 else "in_drawer"
