"""Rolls the robot forward or back until its arm lines up with a spot."""

import math

from egghunt.robot.base_driver import roll_wheels
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import PointFn
from egghunt.robot.stretch_geometry import ARM_FORWARD_OFFSET
from egghunt.world.world_state import WorldState

ALIGN_TOLERANCE = 0.008  # Meters the arm may be off along the robot's forward direction.


class LineUp:
    """Rolls until the spot lies straight out from the arm."""

    def __init__(self, point: PointFn, from_grasp: bool = False, tolerance: float = ALIGN_TOLERANCE) -> None:
        """With from_grasp, the grasp point is lined up from where it really is, which suits any pose of the hand;
        otherwise from where it is with the wrist straight. tolerance is in meters along the robot's forward
        direction."""

        self.point = point
        self.from_grasp = from_grasp
        self.tolerance = tolerance

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Roll toward the line, and report "done" once the arm is on it."""

        robot = world.robot
        forward = (math.cos(robot.yaw), math.sin(robot.yaw))
        x, y, _ = self.point(memory, world)
        if self.from_grasp:
            grasp_x, grasp_y, _ = robot.grasp_point
            along = (x - grasp_x) * forward[0] + (y - grasp_y) * forward[1]
        else:
            along = (x - robot.x) * forward[0] + (y - robot.y) * forward[1] - ARM_FORWARD_OFFSET
        memory.wheels = roll_wheels(along)

        return "done" if abs(along) < self.tolerance else None
