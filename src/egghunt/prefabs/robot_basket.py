"""Builds the basket the robot collects the eggs in, on the back of its base.

It's an open box on the flat top at the back of the base: behind the arm, which comes down to just above the base,
and right of the lift's carriage. Its back and right sides stick out a little past the base, still well within
the circle the robot sweeps when it turns.
With the wrist folded back and tilted down over the basket, the hand reaches its DROP_SPOTS by pulling the arm in
or out and tilting more or less; it sets each egg down at the spot furthest from the eggs already there.
It isn't placed in rooms like other prefabs: attach_robot_basket fixes it onto the robot's base.
It also tells whether a point, like an egg's middle, lies in the basket.
"""

import math

import mujoco

BODY_NAME = "robot_basket"  # The basket's body, a child of the robot's base, at the middle of the floor's underside.
INNER_LENGTH = 0.142  # Meters inside, along the robot's forward direction.
INNER_WIDTH = 0.192  # Meters inside, across the robot.
WALL_HEIGHT = 0.045  # Meters the walls rise above the floor.
THICKNESS = 0.004  # Meters; the floor's and the walls' thickness.
MASS = 0.15  # Kilograms, spread over the parts.
BASKET_COLOR = [0.76, 0.6, 0.38, 1.0]  # Wicker.
# Where the middle of the floor's underside sits in the robot's base frame; the basket's sides run along the base's.
MOUNT_POSITION = (-0.215, -0.08, 0.160)
# Spots in the basket, from the floor's middle, the hand sets eggs down at: where the hand reaches with the wrist
# over the basket, with room around them for an egg.
DROP_SPOTS = ((-0.005, 0.01), (-0.005, -0.06), (0.035, -0.03))


def build_robot_basket() -> mujoco.MjSpec:
    """Build the basket, with its floor's underside middle on the origin."""

    spec = mujoco.MjSpec()
    add_basket(spec.worldbody.add_body(name=BODY_NAME))

    return spec


def attach_robot_basket(robot_spec: mujoco.MjSpec) -> None:
    """Fix the basket onto the robot's base, before the robot is placed in a scene."""

    add_basket(robot_spec.body("base_link").add_body(name=BODY_NAME, pos=list(MOUNT_POSITION)))


def add_basket(body: mujoco.MjsBody) -> None:
    """Add the basket's floor and four walls to a body."""

    half_length, half_width, half_thick = INNER_LENGTH / 2, INNER_WIDTH / 2, THICKNESS / 2
    wall_middle = THICKNESS + WALL_HEIGHT / 2
    parts = [
        ("floor", [0, 0, half_thick], [half_length + THICKNESS, half_width + THICKNESS, half_thick]),
        ("wall_front", [half_length + half_thick, 0, wall_middle], [half_thick, half_width, WALL_HEIGHT / 2]),
        ("wall_back", [-half_length - half_thick, 0, wall_middle], [half_thick, half_width, WALL_HEIGHT / 2]),
        (
            "wall_left",
            [0, half_width + half_thick, wall_middle],
            [half_length + THICKNESS, half_thick, WALL_HEIGHT / 2],
        ),
        (
            "wall_right",
            [0, -half_width - half_thick, wall_middle],
            [half_length + THICKNESS, half_thick, WALL_HEIGHT / 2],
        ),
    ]
    for name, pos, half_size in parts:
        body.add_geom(
            name=name,
            type=mujoco.mjtGeom.mjGEOM_BOX,
            pos=pos,
            size=half_size,
            mass=MASS / len(parts),
            rgba=BASKET_COLOR,
        )


def to_world(spot: tuple[float, float], floor: tuple[float, float, float], yaw: float) -> tuple[float, float, float]:
    """Where a spot in the basket, from the floor's middle, lies on the floor's top, given the middle of the floor's
    underside and the robot's heading, both as they are now."""

    along, across = spot
    x = floor[0] + along * math.cos(yaw) - across * math.sin(yaw)
    y = floor[1] + along * math.sin(yaw) + across * math.cos(yaw)

    return x, y, floor[2] + THICKNESS


def is_inside_robot_basket(point: tuple[float, float, float], floor: tuple[float, float, float], yaw: float) -> bool:
    """Tell whether a point, like an egg's middle, lies in the basket: within its walls and below their top.

    floor is the middle of the floor's underside and yaw the robot's heading, both as they are now.
    """

    delta_x, delta_y = point[0] - floor[0], point[1] - floor[1]
    along = delta_x * math.cos(yaw) + delta_y * math.sin(yaw)
    across = -delta_x * math.sin(yaw) + delta_y * math.cos(yaw)
    height = point[2] - floor[2]

    return abs(along) < INNER_LENGTH / 2 and abs(across) < INNER_WIDTH / 2 and 0 < height < THICKNESS + WALL_HEIGHT
