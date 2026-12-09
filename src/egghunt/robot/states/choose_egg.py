"""Picks the next egg to fetch, or reports that none are left.

The next egg is the one the robot reaches by the shortest drive, measured to where it parks to fetch it.
An egg in a drawer counts as further away by DRAWER_EXTRA, for the drawer it has to open and shut: from a cabinet,
an egg on top is fetched before one in a drawer. Without a floor map, the eggs are fetched in the order listed.
"""

import math
from dataclasses import replace

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.path_planner import plan_path
from egghunt.robot.states.targets import PointFn, toward_egg
from egghunt.world.world_state import WorldState

DRAWER_EXTRA = 1.0  # Meters of driving an egg in a drawer counts as further away.


class ChooseEgg:
    """Takes the egg left that's nearest to drive to, with the direction to reach toward it."""

    def __init__(self, egg_stance: PointFn, drawer_stance: PointFn, floor_stance: PointFn) -> None:
        """egg_stance, drawer_stance and floor_stance give where the robot parks to fetch the memory's egg: one lying
        on top of something, one in the memory's drawer, or one on the floor."""

        self.egg_stance = egg_stance
        self.drawer_stance = drawer_stance
        self.floor_stance = floor_stance

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "found" with the egg in memory, or, with no eggs left, "none_left", or "gave_up" when the robot
        gave up on one of them."""

        if not memory.eggs_left:
            return "gave_up" if memory.gave_up else "none_left"

        if world.floor_map is not None:
            nearest = min(memory.eggs_left, key=lambda egg_id: self.distance(memory, world, egg_id))
            memory.eggs_left.remove(nearest)
            memory.eggs_left.insert(0, nearest)

        memory.egg_id = memory.eggs_left.pop(0)
        memory.approach = memory.approaches[memory.egg_id]

        return "found"

    def distance(self, memory: HuntMemory, world: WorldState, egg_id: str) -> float:
        """Meters to drive to where the robot parks to fetch an egg, with DRAWER_EXTRA for one in a drawer;
        infinite when there's no way there."""

        drawer_id = memory.drawers.get(egg_id)
        extra = 0.0
        if egg_id in memory.on_floor:
            trial = replace(memory, egg_id=egg_id, approach=toward_egg(memory, world, egg_id))
            x, y, _ = self.floor_stance(trial, world)
        elif drawer_id is None:
            trial = replace(memory, egg_id=egg_id, approach=memory.approaches[egg_id])
            x, y, _ = self.egg_stance(trial, world)
        else:
            pull_x, pull_y = world.find_drawer(drawer_id).pull[:2]
            trial = replace(memory, egg_id=egg_id, drawer_id=drawer_id, approach=(-pull_x, -pull_y))
            x, y, _ = self.drawer_stance(trial, world)
            extra = DRAWER_EXTRA

        start = (world.robot.x, world.robot.y)
        path = plan_path(world.floor_map, start, (x, y))
        if path is None:
            return math.inf

        return sum(math.dist(a, b) for a, b in zip([start, *path[:-1]], path, strict=True)) + extra
