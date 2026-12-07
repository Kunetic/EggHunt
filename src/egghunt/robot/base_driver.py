"""Works out wheel speeds that turn or drive the Stretch's base.

The Stretch has two driven wheels. Equal speeds drive it straight;
opposite speeds turn it on the spot. Positive speeds drive forward,
and a faster right wheel turns it left (counterclockwise, seen from above).

Speeds slow down near the goal, so the base doesn't jolt when it stops.
Wheel commands must also change gradually (see ramp_wheels): a sudden jump asks the
wheel motors for more force than they have, and the simulated motors then start to
chatter, which makes the standing robot creep across the floor.
"""

import math

from egghunt.world.world_state import RobotState

MAX_WHEEL_SPEED = 6.0  # The wheel actuators' limit; about 0.1 m/s of driving.
TURN_GAIN = 10.0  # Wheel speed per radian of heading still to turn.
DRIVE_GAIN = 40.0  # Wheel speed per meter still to drive.
MAX_WHEEL_CHANGE = 0.4  # Most a wheel command may change per control tick.


def turn_wheels(robot: RobotState, target_yaw: float) -> tuple[float, float]:
    """Return left and right wheel speeds that turn the base on the spot toward a heading."""

    speed = limit(TURN_GAIN * angle_difference(target_yaw, robot.yaw))

    return -speed, speed


def drive_wheels(robot: RobotState, target: tuple[float, float]) -> tuple[float, float]:
    """Return left and right wheel speeds that drive the base toward a point, steering as it goes."""

    delta_x, delta_y = target[0] - robot.x, target[1] - robot.y
    heading_error = angle_difference(math.atan2(delta_y, delta_x), robot.yaw)

    # Drive slower when the point isn't straight ahead, and steer toward it.
    forward = limit(DRIVE_GAIN * math.hypot(delta_x, delta_y) * max(math.cos(heading_error), 0.0))
    turn = limit(TURN_GAIN * heading_error)

    return limit(forward - turn), limit(forward + turn)


def roll_wheels(distance: float) -> tuple[float, float]:
    """Return wheel speeds that roll the base straight ahead (or back, when negative) by a distance."""

    speed = limit(DRIVE_GAIN * distance)

    return speed, speed


def ramp_wheels(sent: tuple[float, float], wanted: tuple[float, float]) -> tuple[float, float]:
    """Return wheel commands that move from the last ones sent toward the wanted ones, one small step at a time."""

    def step(last: float, goal: float) -> float:
        return last + max(-MAX_WHEEL_CHANGE, min(MAX_WHEEL_CHANGE, goal - last))

    return step(sent[0], wanted[0]), step(sent[1], wanted[1])


def angle_difference(target: float, current: float) -> float:
    """Return how far to turn from one angle to another, in radians, the short way round."""

    return math.atan2(math.sin(target - current), math.cos(target - current))


def limit(speed: float) -> float:
    """Keep a wheel speed within what the wheels can do."""

    return max(-MAX_WHEEL_SPEED, min(MAX_WHEEL_SPEED, speed))
