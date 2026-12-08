"""Lines the grasp point, or the egg in the hand, up with a spot in the robot's basket, by tilting the wrist and
moving the arm.

Folded back over the basket, the gripper points back and a little to the left (OVER_BASKET_HEADING). Tilting it
further down brings the grasp point back toward the wrist, and tilting it up takes it further out, along that
direction. Pulling the arm in or out moves it along the robot's side. Together they bring the hand over a spot in
the basket, much like rolling the base and moving the arm line the hand up with a spot elsewhere.
"""

import math

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import PointFn
from egghunt.robot.stretch_geometry import ARM_MAX, OVER_BASKET_HEADING
from egghunt.world.world_state import WorldState

REACH_PER_RADIAN = 0.18  # Meters the grasp point moves along the gripper per radian of tilt, about.
TILT_SPEED = 0.3  # Radians per second the wrist's pitch target may move at.
ARM_LINE_UP_SPEED = 0.08  # Meters per second the arm's target may move at.
# The steepest tilt down, and the shallowest: tilted further up, the gripper's body hits the arm's inner end.
LOWEST_PITCH = -1.1
HIGHEST_PITCH = -0.45
ALIGN_TOLERANCE = 0.008  # Meters the grasp point may be off the spot.
ALIGNED_SECONDS = 0.3  # Seconds the grasp point must stay lined up, so the wrist and arm have settled.


class LineUpOverBasket:
    """Tilts the wrist and moves the arm until the grasp point, or the egg in the hand, lies over the spot."""

    def __init__(self, point: PointFn, holding: bool = False) -> None:
        """With holding, it's the middle of the memory's egg, in the hand, that's lined up."""

        self.point = point
        self.holding = holding
        self.last_time = 0.0
        self.aligned_since: float | None = None

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        self.last_time = world.time
        self.aligned_since = None

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Move toward the spot, and report "done" once the grasp point (or egg) has stayed over it for a moment."""

        robot = world.robot
        x, y, _ = self.point(memory, world)
        moved_x, moved_y, _ = world.find(memory.egg_id).position if self.holding else robot.grasp_point
        error_x, error_y = x - moved_x, y - moved_y

        # Tilting moves the hand along the gripper, and the arm moves it toward the robot's right: split the error
        # into those two directions.
        along_x, along_y = math.cos(robot.yaw + OVER_BASKET_HEADING), math.sin(robot.yaw + OVER_BASKET_HEADING)
        arm_x, arm_y = math.sin(robot.yaw), -math.cos(robot.yaw)
        determinant = along_x * arm_y - along_y * arm_x
        along = (error_x * arm_y - error_y * arm_x) / determinant
        out = (along_x * error_y - along_y * error_x) / determinant

        elapsed = world.time - self.last_time
        self.last_time = world.time
        tilt = limit(along / REACH_PER_RADIAN, TILT_SPEED * elapsed)
        reach = limit(out, ARM_LINE_UP_SPEED * elapsed)
        memory.targets["wrist_pitch"] = min(max(memory.targets["wrist_pitch"] + tilt, LOWEST_PITCH), HIGHEST_PITCH)
        memory.targets["arm"] = min(max(memory.targets["arm"] + reach, 0.0), ARM_MAX)

        if math.hypot(error_x, error_y) >= ALIGN_TOLERANCE:
            self.aligned_since = None
            return None
        if self.aligned_since is None:
            self.aligned_since = world.time

        return "done" if world.time - self.aligned_since >= ALIGNED_SECONDS else None


def limit(value: float, largest: float) -> float:
    """A value, kept within plus or minus largest."""

    return max(-largest, min(largest, value))
