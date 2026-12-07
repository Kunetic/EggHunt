"""Measured sizes and handy poses of the Stretch 3, for planning its moves.

The arm reaches out sideways, to the robot's right (its -y side).
Measured in the simulation with the wrist straight (yaw and pitch 0).
"""

ARM_SIDE_REACH = 0.417  # Meters sideways from the base's center to the grasp point, arm pulled in.
ARM_FORWARD_OFFSET = -0.022  # Meters along the robot's forward direction from the base's center to the arm.
GRASP_ABOVE_LIFT = 0.105  # Meters from the lift's target to the grasp point's height; the lift sags a little.
ARM_MAX = 0.52  # The arm's longest extension.
ARM_SPEED = 0.15  # Meters per second the arm is moved at; its motor alone would go about 0.7.
LIFT_SPEED = 0.2  # Meters per second the lift is moved at; its motor alone would go 1 to 1.5.
LIFT_MIN_FOR_STOWING = 0.3  # Below this the folded gripper rests on the base.
STOWED_RADIUS = 0.26  # Meters from the base's center to its farthest part, with the gripper folded in.

GRIPPER_OPEN = 0.04
# Closing target for a gentle grip on an egg: about 1 cm past touching it. Squeezing harder
# bends the springy rubber fingertips, which then roll the egg out while driving and fling it
# away when the gripper opens.
GRIPPER_CLOSED = -0.01

# Partial poses: actuator targets that are set together.
WRIST_STRAIGHT = {"wrist_yaw": 0.0, "wrist_pitch": 0.0}
WRIST_STOWED = {"wrist_yaw": 2.7, "wrist_pitch": 0.0}  # Folded in over the base for driving, 10 cm clear of the mast.
GRIPPER_OPENED = {"gripper": GRIPPER_OPEN}
GRIPPER_CLOSED_POSE = {"gripper": GRIPPER_CLOSED}
# Where the joints stand when the robot is placed; the hunt glides them from there.
STARTING_TARGETS = {"lift": 0.0, "arm": 0.0, **WRIST_STRAIGHT, **GRIPPER_OPENED}
