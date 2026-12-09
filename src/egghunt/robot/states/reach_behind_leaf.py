"""Reaches the hand in behind a door's leaf, past its free edge, turning the fingers in toward the hinge on the way.

The robot stands sideways to the door, beyond its free edge, its arm pointing at the doorway, the fingers straight
along the arm (see egg_hunt_controller.pulling_door_sideways). As the arm extends, the fingers turn in toward the
hinge, but only as far as keeps them clear of the leaf's free edge (see door_pull.clear_yaw): so they end square to
the arm, the gripper's bar behind the leaf, without snagging the edge on the way. The wheels hold the base still.
"""

import math

from egghunt.robot.door_pull import LEAF_THICKNESS, clear_yaw, hold_base
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import glide
from egghunt.robot.stretch_geometry import ARM_MAX, TURNED_SIDE_REACH
from egghunt.world.world_state import WorldState
from scene_toolkit.scene.doors import CASING_THICKNESS

BAR_PAST_EDGE = -0.02  # Meters in from the free edge the wrist ends up; past the edge, outside it, when negative.
WALL_CLEAR = 0.04  # Meters the grasp point keeps off the casing round the doorway, on the wall's face.
# The least the arm may point toward the wall, as a share of its reach, when working out how far it may extend: so a
# hand reaching nearly along the wall isn't let out without end.
LEAST_TOWARD_WALL = 0.2
SHUT_BACK = math.radians(2)  # Pushed this much further shut, the door is caught by the hand, and the reach is stuck.
THERE = 0.01  # Meters, and radians of wrist yaw, from the goal that count as there.
TOO_LONG = 20.0  # Seconds the reach may take.


class ReachBehindLeaf:
    """Extends the arm to put the gripper's bar some distance behind the leaf at its free edge, turning the fingers in
    to a wrist yaw on the way, as fast as they stay clear of the edge, while the base holds still."""

    def __init__(self, bar_behind: float, wrist_yaw: float, reach_speed: float, turn_rate: float) -> None:
        """bar_behind is in meters behind the leaf's back face; wrist_yaw is the fingers' yaw at the end, square to
        the arm; reach_speed in meters per second the arm extends at; turn_rate in radians per second the fingers
        turn at, at most."""

        self.bar_behind = bar_behind
        self.wrist_yaw = wrist_yaw
        self.reach_speed = reach_speed
        self.turn_rate = turn_rate
        self.base = (0.0, 0.0, 0.0)
        self.goal = 0.0
        self.start_angle = 0.0
        self.started = 0.0
        self.last_time = 0.0

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Work out how far the arm extends, from where the base stands."""

        door = world.find_door(memory.door_id)
        robot = world.robot
        self.base = (robot.x, robot.y, robot.yaw)
        # The arm reaches out to the robot's right; turned square to it, the fingers reach TURNED_SIDE_REACH out.
        right = (math.sin(robot.yaw), -math.cos(robot.yaw))
        bar_x, bar_y = door.leaf_point(BAR_PAST_EDGE, -LEAF_THICKNESS - self.bar_behind)
        wrist_out = (bar_x - robot.x) * right[0] + (bar_y - robot.y) * right[1]
        self.goal = min(max(wrist_out - TURNED_SIDE_REACH, 0.0), ARM_MAX)
        self.start_angle = door.angle
        self.started = world.time
        self.last_time = world.time

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Extend and turn the fingers in; report "done" once there or after TOO_LONG, or "stuck" if the hand
        pushes the door shut."""

        seconds = world.time - self.last_time
        self.last_time = world.time
        door = world.find_door(memory.door_id)
        robot = world.robot
        hold_base(memory, robot, self.base)

        # Extend no further than keeps the grasp point WALL_CLEAR off the casing round the doorway.
        grasp_x, grasp_y, _ = robot.grasp_point
        depth = (grasp_x - door.hinge[0]) * door.opens_to[0] + (grasp_y - door.hinge[1]) * door.opens_to[1]
        right = (math.sin(robot.yaw), -math.cos(robot.yaw))
        toward_wall = max(LEAST_TOWARD_WALL, -(right[0] * door.opens_to[0] + right[1] * door.opens_to[1]))
        wall_limit = robot.arm + (depth - CASING_THICKNESS - WALL_CLEAR) / toward_wall
        goal = min(self.goal, max(wall_limit, 0.0))
        memory.targets["arm"] = glide(memory.targets["arm"], goal, self.reach_speed * seconds)

        allowed = clear_yaw(door, robot, robot.wrist_yaw, self.wrist_yaw)
        memory.targets["wrist_yaw"] = glide(memory.targets["wrist_yaw"], allowed, self.turn_rate * seconds)

        if door.angle < self.start_angle - SHUT_BACK:
            return "stuck"
        there = abs(robot.arm - self.goal) < THERE and abs(memory.targets["wrist_yaw"] - self.wrist_yaw) < THERE

        return "done" if there or world.time - self.started > TOO_LONG else None
