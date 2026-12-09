"""Measured sizes and handy poses of the Stretch 3, for planning its moves.

The arm reaches out sideways, to the robot's right (its -y side).
Measured in the simulation with the wrist straight (yaw and pitch 0).
"""

import math

ARM_SIDE_REACH = 0.417  # Meters sideways from the base's center to the grasp point, arm pulled in.
ARM_FORWARD_OFFSET = -0.022  # Meters along the robot's forward direction from the base's center to the arm.
GRASP_ABOVE_LIFT = 0.105  # Meters from the lift's target to the grasp point's height; the lift sags a little.
ARM_MAX = 0.52  # The arm's longest extension.
ARM_SPEED = 0.15  # Meters per second the arm is moved at; its motor alone would go about 0.7.
LIFT_SPEED = 0.2  # Meters per second the lift is moved at; its motor alone would go 1 to 1.5.
LIFT_MAX = 1.1  # The lift's highest position, from the model's joint range.
LIFT_MIN_FOR_STOWING = 0.3  # Below this the folded gripper rests on the base.
# Where the lift starts when the robot is placed. Down at 0, where Menagerie starts it, the wrist sinks into the base,
# and the robot jolts as the two are pushed apart.
START_LIFT = 0.3
STOWED_RADIUS = 0.26  # Meters from the base's center to its farthest part, with the gripper folded in.
BASE_HALF_WIDTH = 0.18  # Meters from the base's center to its side, the robot's basket included.

GRIPPER_OPEN = 0.04
# Closing target for a gentle grip on an egg: about 1 cm past touching it. Squeezing harder
# bends the springy rubber fingertips, which then roll the egg out while driving and fling it
# away when the gripper opens.
GRIPPER_CLOSED = -0.01

# With the wrist pointing the gripper straight down, the grasp point lies this much lower than with it straight,
# and this far sideways from the base's center with the arm pulled in: about 5 cm past the base's side.
DOWN_GRASP_ABOVE_LIFT = GRASP_ABOVE_LIFT - 0.244
DOWN_SIDE_REACH = ARM_SIDE_REACH - 0.296
# With the wrist turned (WRIST_TURNED), the grasp point lies this far forward of the base's center, and this far
# sideways with the arm pulled in; it's as high as with the wrist straight.
TURNED_FORWARD_REACH = 0.248
TURNED_SIDE_REACH = ARM_SIDE_REACH - 0.271
# With the wrist pointing forward and to the left (WRIST_FORWARD_LEFT), the grasp point lies this far forward of the
# base's center, about 6 cm past the base's front, and this far sideways with the arm pulled in: negative, since it's
# on the left.
FORWARD_LEFT_REACH = 0.111
FORWARD_LEFT_SIDE_REACH = -0.076

# Partial poses: actuator targets that are set together.
WRIST_STRAIGHT = {"wrist_yaw": 0.0, "wrist_pitch": 0.0, "wrist_roll": 0.0}
# Radians; the wrist yaw's lower end. There the fingers point back toward the robot's rear, about 80 degrees from
# straight out along the arm.
WRIST_YAW_LOWEST = -1.39
# Folded in over the base for driving, 10 cm clear of the mast.
WRIST_STOWED = {"wrist_yaw": 2.7, "wrist_pitch": 0.0, "wrist_roll": 0.0}
# Pointing down, with the fingers closing across the arm. Along the arm, past the grasp point, the gripper's body
# sticks out about 9 cm, 13 to 23 cm above the grasp point, and the wrist above it about 5 cm, 24 to 34 cm above it.
WRIST_DOWN = {"wrist_yaw": 0.0, "wrist_pitch": -1.57, "wrist_roll": 0.0}
# Turned to point level along the robot's forward direction, rolled so the fingers close up and down, like on
# a drawer handle's bar. Along the arm, past the grasp point, the gripper's body sticks out about 4.5 cm,
# and the wrist about 5 cm, 6 to 11 cm above the grasp point.
WRIST_TURNED = {"wrist_yaw": 1.57, "wrist_pitch": 0.0, "wrist_roll": -1.57}
# WRIST_TURNED, but yawed a little toward the way the arm reaches, for a drawer's handle: the hand then reaches
# a little further out, keeping the wrist clear of the drawer's front.
WRIST_TOWARD_HANDLE = {**WRIST_TURNED, "wrist_yaw": 1.37}
# WRIST_TURNED, but yawed back toward the arm itself, to get the open hand away from a drawer's handle: from
# WRIST_TOWARD_HANDLE, the grasp point swings about 17 cm back from the drawer's front, with the arm left where it is.
WRIST_AWAY_FROM_HANDLE = {**WRIST_TURNED, "wrist_yaw": 2.0}
# Pointing level along the robot's forward direction, rolled so the fingers close up and down, for a door's lever on
# the robot's right: the lower finger then lies across the lever. It's WRIST_TURNED, but the grasp point sits this far
# sideways with the arm pulled in, as measured in the simulation, where the turned wrist sags a little under the hand.
WRIST_AHEAD = WRIST_TURNED
AHEAD_SIDE_REACH = 0.134
# Pointing forward and to the left, with the arm pulled in, for a door's lever on the robot's left; tipped up a little,
# like WRIST_AHEAD rolled so the fingers close up and down. Pointing that way, the lower finger runs toward the lever's
# spindle: level, its rubber tip would catch on the lever as it turns down, and jam it.
WRIST_FORWARD_LEFT = {"wrist_yaw": 2.6, "wrist_pitch": 0.4, "wrist_roll": -1.57}
# Folded back over the robot's own basket, on the back of the base, and tilted down. Turning between this and
# WRIST_STOWED, the gripper passes the mast: it does so tilted (WRIST_TILTED_STOWED), since level its fingertips hit it.
WRIST_OVER_BASKET = {"wrist_yaw": 4.3, "wrist_pitch": -0.67, "wrist_roll": 0.0}
OVER_BASKET_HEADING = math.radians(156.5)  # Which way the gripper points then, from the robot's heading.
WRIST_TILTED_STOWED = {**WRIST_STOWED, "wrist_pitch": WRIST_OVER_BASKET["wrist_pitch"]}
GRIPPER_OPENED = {"gripper": GRIPPER_OPEN}
# Open just wide enough to let go of an egg: the pads about 7 cm apart. Opened all the way at once, the springy pads
# fling the egg they let go of, and they swing out about 12 cm to either side.
GRIPPER_AJAR = {"gripper": 0.01}
# Open about halfway, the fingertips about 14 cm apart: wide enough to let go of an egg wedged between them on top of
# other eggs, and still inside the robot's basket.
GRIPPER_HALF_OPEN = {"gripper": 0.02}
GRIPPER_CLOSED_POSE = {"gripper": GRIPPER_CLOSED}
# Where the joints stand when the robot is placed; the hunt glides them from there.
STARTING_TARGETS = {"lift": START_LIFT, "arm": 0.0, **WRIST_STRAIGHT, **GRIPPER_OPENED}
