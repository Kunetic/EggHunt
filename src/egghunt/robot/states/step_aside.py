"""Rolls the robot along its heading, clear of the open drawer beside it, before it sets an egg down in its basket.

The egg comes out of a drawer before the drawer is shut, so the hand is free to push it. Over the basket, the hand sits
on the robot's right, the side the drawer is on, and coming down to the basket it would land on a drawer front that
reaches up past it, and tip the robot over. The robot can't drive sideways, away from the drawer, but it can roll along
the furniture until the spot over the basket lies past the drawer's side. The flow that shuts the drawer afterwards
lines the robot up with the handle again, so it rolls back on its own.
"""

import math

from egghunt.robot.base_driver import roll_wheels
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.line_up import ALIGN_TOLERANCE
from egghunt.robot.states.targets import drop_spot
from egghunt.world.floor_map import FloorMap
from egghunt.world.world_state import WorldState

# Meters past the drawer's side the spot over the basket goes: room for the gripper's body and fingers around the egg.
ASIDE_MARGIN = 0.1
# Meters above the floor the lowest part of the hand comes to, setting an egg in the basket. Measured about 0.16, from
# each part's bounding sphere, so a little low. A drawer front lower than this can stay where it is.
HAND_LOWEST_OVER_BASKET = 0.16
PATH_STEP = 0.02  # Meters between the spots checked on the floor map along the way.


class StepAside:
    """Rolls the robot along its heading until the spot over its basket lies clear of the memory's drawer."""

    def __init__(self) -> None:
        self.goal = 0.0  # Where along its heading the robot's middle goes.
        self.outcome: str | None = None  # The outcome, when it was clear from the start.

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Work out how far to roll, and which way: the shorter way that's free on the floor map."""

        robot = world.robot
        forward = (math.cos(robot.yaw), math.sin(robot.yaw))
        drawer = world.find_drawer(memory.drawer_id)
        here = robot.x * forward[0] + robot.y * forward[1]
        self.goal, self.outcome = here, None
        if drawer.top <= HAND_LOWEST_OVER_BASKET:
            self.outcome = "not_needed"
            return

        middle = drawer.front[0] * forward[0] + drawer.front[1] * forward[1]
        spot_x, spot_y, _ = drop_spot(memory, world)
        spot = spot_x * forward[0] + spot_y * forward[1]
        reach = drawer.half_width + ASIDE_MARGIN
        if abs(spot - middle) >= reach:
            self.outcome = "not_needed"
            return

        for roll in sorted((middle + reach - spot, middle - reach - spot), key=abs):
            if way_free(world.floor_map, (robot.x, robot.y), forward, roll):
                self.goal = here + roll
                return
        self.outcome = "blocked"

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Roll toward the spot; report "done" once there, or the outcome found at the start."""

        if self.outcome:
            return self.outcome

        robot = world.robot
        along = self.goal - (robot.x * math.cos(robot.yaw) + robot.y * math.sin(robot.yaw))
        memory.wheels = roll_wheels(along)

        return "done" if abs(along) < ALIGN_TOLERANCE else None


def way_free(floor_map: FloorMap | None, start: tuple[float, float], forward: tuple[float, float], roll: float) -> bool:
    """Tell whether the robot's middle can roll some way along a direction, every spot on the way free on the map."""

    if floor_map is None:
        return True

    steps = max(1, math.ceil(abs(roll) / PATH_STEP))
    for step in range(1, steps + 1):
        distance = roll * step / steps
        if not floor_map.is_free(
            *floor_map.cell_at(start[0] + forward[0] * distance, start[1] + forward[1] * distance)
        ):
            return False

    return True
