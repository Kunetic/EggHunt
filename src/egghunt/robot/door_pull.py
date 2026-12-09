"""Where the hand goes, and how it's steered there, while the robot pulls a door open by its leaf's free edge.

After pulling the door a little open by its lever, the robot hooks its fingers round the free edge, behind the leaf,
and keeps them there while it backs up and turns (see egg_hunt_controller.pulling_door). The hand is steered as a
whole: the wheels move it along the robot's heading, the arm sideways, and a turn of the base can be mixed in.

Pulling a door hinged on its right, the robot stands sideways to the door instead, and hooks the gripper behind the
leaf, its fingers square to the arm, while the base holds still (see hold_base and clear_yaw).
"""

import math

from egghunt.robot.base_driver import DRIVE_GAIN, TURN_GAIN, angle_difference, limit
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.targets import PointFn, glide
from egghunt.robot.stretch_geometry import ARM_MAX, ARM_SIDE_REACH, ARM_SPEED, TURNED_SIDE_REACH
from egghunt.world.world_state import DoorState, RobotState, WorldState

LEAF_THICKNESS = 0.04  # Meters; the leaf's back face lies this far behind the face it's pulled from.
# Meters behind the leaf's back face the grasp point hooks: the rubber fingertips, 4 cm across, sit about 2 cm
# behind the grasp point, so they then just clear the back face.
HOOK_GAP = 0.05
HOOK_IN = 0.07  # Meters in from the free edge the grasp point hooks.
# The angle between the fingers and the leaf, the fingertips pointing in behind it, toward the hinge: the fingers then
# pass round the free edge, outside it, while the fingertips lie well behind the back face.
HOOK_CURL = math.radians(25)
WRIST_YAW_SPEED = 0.8  # Radians per second the wrist turns at while the hand is hooked.
WRIST_YAW_MIN = -1.3  # Radians; below this, a wrist yaw is turned the other way round, past its upper end.
FINGER_LENGTH = ARM_SIDE_REACH - TURNED_SIDE_REACH  # Meters from the wrist's yaw axis to the grasp point.
FINGER_HALF_WIDTH = 0.02  # Meters; half the closed fingers' width, with the rubber tips.
# Meters past the free edge that the part of the fingers still in front of the leaf's back face keeps, while they
# turn in behind it: the gripper's body, by the wrist, is wider than the fingers.
EDGE_CLEAR = 0.05
YAW_STEP = 0.01  # Radians between the wrist yaws clear_yaw tries.
# Meters further in toward the lever's spindle than door_crossing.pull_grip_spot the hand grips the lever, standing
# sideways to the door: the fingers then sit further from the bar's tip, which they slide off while pulling.
SIDE_GRIP_IN = 0.01
# Meters from the lever's spindle to where the hand grips the pull-side lever, standing sideways to the door, along
# the bar: the bar's middle lies 5.5 cm from the spindle, the world state's lever spot 1.5 cm further out, and
# pull_grip_spot PULL_GRIP_OUT beyond that; the hand grips SIDE_GRIP_IN back in from there.
LEVER_GRIP_RADIUS = 0.10 - SIDE_GRIP_IN


def hook_spot(door: DoorState, closer: float = 0.0, angle: float | None = None) -> tuple[float, float]:
    """Where the grasp point hooks behind the leaf, some distance closer to the back face, with the leaf where it is
    now or open by an angle."""

    return door.leaf_point(HOOK_IN, -LEAF_THICKNESS - HOOK_GAP + closer, angle)


def is_behind_leaf(door: DoorState, x: float, y: float) -> bool:
    """Tell whether a level point lies just behind the leaf's back face, where the hooked hand keeps hold of it."""

    _, out = door.leaf_coords(x, y)

    return -0.15 < out < -LEAF_THICKNESS + 0.005


def curl_yaw(door: DoorState, robot_yaw: float) -> float:
    """The wrist yaw that points the fingers in behind the leaf, toward the hinge, at HOOK_CURL to it."""

    along, normal = door.leaf_directions(door.angle)
    finger_x = -along[0] * math.cos(HOOK_CURL) - normal[0] * math.sin(HOOK_CURL)
    finger_y = -along[1] * math.cos(HOOK_CURL) - normal[1] * math.sin(HOOK_CURL)
    # The arm points a quarter turn to the right of the robot's heading; the wrist yaw turns the fingers from there.
    yaw = math.atan2(finger_y, finger_x) - (robot_yaw - math.pi / 2)
    yaw = math.atan2(math.sin(yaw), math.cos(yaw))

    return yaw if yaw > WRIST_YAW_MIN else yaw + 2 * math.pi


def turn_wrist_toward(memory: HuntMemory, goal: float, seconds: float) -> None:
    """Move the wrist yaw's target toward a goal, at WRIST_YAW_SPEED."""

    memory.targets["wrist_yaw"] = glide(memory.targets["wrist_yaw"], goal, WRIST_YAW_SPEED * seconds)


def steer_hand(
    memory: HuntMemory, world: WorldState, target: tuple[float, float], seconds: float, turn: float = 0.0
) -> tuple[float, float]:
    """Steer the grasp point toward a level spot: roll the base along its heading and move the arm sideways, at the
    arm's usual speed, with a turn of the base (a wheel speed) mixed in. Return how far the spot still is ahead of
    the grasp point and out to the arm's side."""

    robot = world.robot
    grasp_x, grasp_y, _ = robot.grasp_point
    dx, dy = target[0] - grasp_x, target[1] - grasp_y
    ahead = dx * math.cos(robot.yaw) + dy * math.sin(robot.yaw)
    # The arm reaches out to the robot's right.
    sideways = dx * math.sin(robot.yaw) - dy * math.cos(robot.yaw)

    drive = limit(DRIVE_GAIN * ahead)
    memory.wheels = (limit(drive - turn), limit(drive + turn))
    reach = min(max(robot.arm + sideways, 0.0), ARM_MAX)
    memory.targets["arm"] = glide(memory.targets["arm"], reach, ARM_SPEED * seconds)

    return ahead, sideways


def hold_base(memory: HuntMemory, robot: RobotState, base: tuple[float, float, float]) -> None:
    """Drive the wheels to hold the base at a pose (x, y, yaw): roll back what it's been dragged along its heading,
    and turn back what it's been turned. Standing still alone, the wheels give way to a hard pull on the arm."""

    x, y, yaw = base
    ahead = (x - robot.x) * math.cos(robot.yaw) + (y - robot.y) * math.sin(robot.yaw)
    drive = limit(DRIVE_GAIN * ahead)
    turn = limit(TURN_GAIN * angle_difference(yaw, robot.yaw))
    memory.wheels = (limit(drive - turn), limit(drive + turn))


def clear_yaw(door: DoorState, robot: RobotState, wrist_yaw: float, goal: float) -> float:
    """The wrist yaw nearest to a goal, turning from the wrist yaw now toward it, at which the fingers stay clear of
    the leaf's free edge as the hand reaches in behind the leaf from beyond the edge.

    The fingers turn about the wrist. The part of them still in front of the leaf's back face must stay EDGE_CLEAR
    past the free edge: up to where they cross behind the back face, or all of them while the fingertips are in front
    of it. Once the wrist itself is behind the leaf, the fingers may turn all the way.
    """

    arm_angle = robot.yaw - math.pi / 2  # The way the arm points; the wrist yaw turns the fingers from there.
    grasp_x, grasp_y, _ = robot.grasp_point
    wrist_x = grasp_x - math.cos(arm_angle + wrist_yaw) * FINGER_LENGTH
    wrist_y = grasp_y - math.sin(arm_angle + wrist_yaw) * FINGER_LENGTH
    wrist_along, wrist_out = door.leaf_coords(wrist_x, wrist_y)
    back_face = -LEAF_THICKNESS - FINGER_HALF_WIDTH
    width = math.dist(door.hinge, door.free_edge)
    along, normal = door.leaf_directions(door.angle)
    direction = 1 if goal > wrist_yaw else -1

    best = wrist_yaw
    for step in range(1, int(abs(goal - wrist_yaw) / YAW_STEP) + 1):
        yaw = wrist_yaw + direction * step * YAW_STEP
        if wrist_out > back_face:
            finger_x, finger_y = math.cos(arm_angle + yaw), math.sin(arm_angle + yaw)
            finger_along = finger_x * along[0] + finger_y * along[1]
            finger_out = finger_x * normal[0] + finger_y * normal[1]
            if finger_out >= 0:
                break  # The fingers would turn away from behind the leaf.
            reach = min((wrist_out - back_face) / -finger_out, FINGER_LENGTH)
            if wrist_along + finger_along * reach < width + EDGE_CLEAR:
                break
        best = yaw

    return goal if abs(goal - best) < YAW_STEP else best


def lever_turn(memory: HuntMemory, world: WorldState) -> float:
    """How far, in radians, the lever held in the hand has turned down: from how far the lift has come down since the
    hand gripped it at rest, the grip spot LEVER_GRIP_RADIUS out from the spindle."""

    drop = (memory.lever_grip_lift - world.robot.lift) / LEVER_GRIP_RADIUS

    return math.asin(min(max(drop, 0.0), 1.0))


def toward_spindle(spot: PointFn, shift: float) -> PointFn:
    """A spot on the lever of the door being pulled open, moved some distance along the bar toward its spindle."""

    def moved(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
        door = world.find_door(memory.door_id)
        x, y, z = spot(memory, world)
        # The lever points from its spindle toward the hinge, so the spindle lies along the leaf from the grip.
        (along_x, along_y), _ = door.leaf_directions(door.angle)

        return x + along_x * shift, y + along_y * shift, z

    return moved


def on_turned_lever(spot: PointFn) -> PointFn:
    """A level spot on the held lever's bar, given where it is with the lever at rest, moved along the bar as the
    lever turns: the grip spot swings round the spindle, toward it, as it goes down."""

    def turned(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
        door = world.find_door(memory.door_id)
        x, y, z = spot(memory, world)
        turn = lever_turn(memory, world)
        # The lever points from its spindle toward the hinge, so the spindle lies along the leaf from the grip.
        (along_x, along_y), _ = door.leaf_directions(door.angle)
        inward = LEVER_GRIP_RADIUS * (1 - math.cos(turn))

        return x + along_x * inward, y + along_y * inward, z - LEVER_GRIP_RADIUS * math.sin(turn)

    return turned
