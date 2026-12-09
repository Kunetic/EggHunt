"""Tells where the egg being fetched lies: up on something, on the floor, or in a drawer, and then whether the robot
can start on that drawer right where it stands."""

import math

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import PointFn, toward_egg
from egghunt.world.world_state import WorldState

NEAR_STANCE = 0.3  # Meters from the drawer's stance that count as standing at the drawer already.
# Meters a drawer may be out and still count as shut: bumped, like by the robot fetching an egg from the furniture's
# top, a shut drawer may be out a little, and the robot would work on it from wherever it stands.
NEARLY_SHUT = 0.01


class WhereIsEgg:
    """Sets the drawer and the reach direction for an egg in a drawer, or the reach direction for one on the floor,
    and reports where the egg is.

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
        """Report "on_top" for an egg up on something, "on_floor" for one on the floor, "in_drawer" for one in
        a drawer to drive to, or "beside_open_drawer" for one in an open drawer the robot stands at already."""

        memory.drawer_id = memory.drawers.get(memory.egg_id)
        if memory.egg_id in memory.on_floor:
            memory.approach = toward_egg(memory, world, memory.egg_id)
            return "on_floor"
        if memory.drawer_id is None:
            return "on_top"

        drawer = world.find_drawer(memory.drawer_id)
        memory.approach = (-drawer.pull[0], -drawer.pull[1])
        x, y, _ = self.drawer_stance(memory, world)
        near = math.hypot(x - world.robot.x, y - world.robot.y) < NEAR_STANCE

        return "beside_open_drawer" if near and drawer.opening > NEARLY_SHUT else "in_drawer"
