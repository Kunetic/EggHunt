"""Chooses to reach toward a spot from where the robot is now, straight across."""

import math

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import PointFn
from egghunt.world.world_state import WorldState


class AimAt:
    """Sets the reach direction to point from the robot toward a spot."""

    def __init__(self, point: PointFn) -> None:
        self.point = point

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Store the level direction from the robot to the spot, and report "done"."""

        x, y, _ = self.point(memory, world)
        delta_x, delta_y = x - world.robot.x, y - world.robot.y
        length = math.hypot(delta_x, delta_y) or 1.0
        memory.approach = (delta_x / length, delta_y / length)

        return "done"
