"""Pulls a door further open by its leaf's free edge with the arm alone, the gripper hooked behind the leaf.

The robot stands sideways to the door, its arm pointing at the doorway, the fingers square to the arm behind the leaf
(see reach_behind_leaf). Pulling the arm in drags the edge toward the robot, while the wheels hold the base still.
"""

import math

from egghunt.robot.door_pull import hold_base, is_behind_leaf, turn_wrist_toward
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

ARM_END = 0.02  # Meters out the arm pulls in to, at the least.
NEARLY_IN = 0.01  # Meters short of ARM_END that count as pulled in.
# Meters of leaf the grasp point keeps beyond it, toward the free edge: with less, the edge is about to slip off the
# fingers, and the pull stops.
EDGE_KEEP = 0.03
TOO_LONG = 30.0  # Seconds the pull may take.


class PullEdgeWithArm:
    """Pulls the arm in at a speed, keeping the fingers at a wrist yaw, until the door is open so far, the edge is
    about to slip off the fingers or the arm is in."""

    def __init__(self, speed: float, until: float, wrist_yaw: float) -> None:
        """speed is in meters per second; until in radians open; wrist_yaw is the fingers' yaw, behind the leaf."""

        self.speed = speed
        self.until = until
        self.wrist_yaw = wrist_yaw
        self.base = (0.0, 0.0, 0.0)
        self.started = 0.0
        self.last_time = 0.0

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Hold the base where it stands."""

        robot = world.robot
        self.base = (robot.x, robot.y, robot.yaw)
        self.started = world.time
        self.last_time = world.time

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Pull in; report "done" once the pull is over, or after TOO_LONG."""

        seconds = world.time - self.last_time
        self.last_time = world.time
        door = world.find_door(memory.door_id)
        robot = world.robot
        hold_base(memory, robot, self.base)
        memory.targets["arm"] = max(memory.targets["arm"] - self.speed * seconds, ARM_END)
        turn_wrist_toward(memory, self.wrist_yaw, seconds)

        grasp_x, grasp_y, _ = robot.grasp_point
        along, _ = door.leaf_coords(grasp_x, grasp_y)
        about_to_slip = along > math.dist(door.hinge, door.free_edge) - EDGE_KEEP
        pulled_in = robot.arm < ARM_END + NEARLY_IN
        over = pulled_in or about_to_slip or door.angle > self.until or not is_behind_leaf(door, grasp_x, grasp_y)

        return "done" if over or world.time - self.started > TOO_LONG else None
