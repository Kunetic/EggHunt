"""Picks up one object with the Stretch, in a fixed sequence of steps.

The Stretch's arm reaches out sideways, to the robot's right (its -y side).
So the robot parks next to the object, turns its side toward it, and then:
raises the lift above the object, extends the arm, lowers the gripper around
the object, closes the gripper and lifts the object up.

The controller only reads the world state and returns actuator targets.
Each call moves the sequence on when the current step is finished.
"""

import math

from egghunt.robot.base_driver import angle_difference, drive_wheels, roll_wheels, turn_wheels
from egghunt.world.world_state import WorldState

STEPS = ["face_stance", "drive", "face_side", "align", "raise", "reach", "lower", "close", "pick_up", "done"]

ARM_REACH_RETRACTED = 0.42  # Meters sideways from the base's center to the grasp point, arm pulled in.
STANCE_ARM_EXTENSION = 0.25  # How far we plan to extend the arm, which sets where the robot parks.
GRASP_HEIGHT_ABOVE_LIFT = 0.11  # Meters from the lift's position to the grasp point's height.
CLEARANCE = 0.08  # Meters the gripper stays above the object while reaching over it.
PICK_UP_HEIGHT = 0.15  # Meters the object is lifted at the end.

GRIPPER_OPEN = 0.04
GRIPPER_CLOSED = -0.02
GRIP_SECONDS = 1.5  # Time for the fingers to close firmly.

STANCE_TOLERANCE = 0.03  # Meters.
FACING_TOLERANCE = math.radians(3)  # Close enough when turning toward a spot to drive to.
SIDE_TOLERANCE = math.radians(0.5)  # Close enough when turning the arm toward the object.
ALIGN_TOLERANCE = 0.008  # Meters the grasp point may be off along the robot's forward direction.
STILL_DISTANCE = 0.0002  # Meters a joint may move per call and still count as standing still.
STILL_CALLS = 10  # Calls a joint must stand still before a move counts as finished.
STEP_TIMEOUT = 60.0  # Seconds before a step that doesn't finish counts as failed.


class GraspController:
    """Drives to an object, picks it up, and reports when it's done or has failed."""

    def __init__(self, object_id: str, approach: tuple[float, float]) -> None:
        """Pick up the object with this id, reaching for it in the approach direction (a level unit vector)."""

        self.object_id = object_id
        self.approach = approach
        self.step = STEPS[0]
        self.step_started = None
        self.failed = False
        self.wheels = (0.0, 0.0)
        self.targets = {"lift": 0.0, "arm": 0.0, "gripper": GRIPPER_OPEN, "wrist_yaw": 0.0, "wrist_pitch": 0.0}
        self.last_value = None
        self.still_calls = 0

        # The arm points along the robot's -y side, so this heading points the arm along the approach.
        self.side_yaw = math.atan2(approach[0], -approach[1])

    @property
    def finished(self) -> bool:
        """Tell whether the controller is done, either with the object lifted or after a failure."""

        return self.step == "done" or self.failed

    def update(self, world: WorldState) -> dict[str, float]:
        """Move the sequence on and return a target for each actuator, by actuator name."""

        if self.step_started is None:
            self.step_started = world.time
        self.wheels = (0.0, 0.0)

        if not self.finished and getattr(self, f"do_{self.step}")(world):
            self.next_step()
        elif world.time - self.step_started > STEP_TIMEOUT:
            self.failed = True

        left, right = self.wheels
        return {**self.targets, "left_wheel_vel": left, "right_wheel_vel": right}

    def next_step(self) -> None:
        """Go on to the next step of the sequence."""

        self.step = STEPS[STEPS.index(self.step) + 1]
        self.step_started = None
        self.last_value = None
        self.still_calls = 0

    # The steps. Each returns True once it's finished.

    def do_face_stance(self, world: WorldState) -> bool:
        """Raise the arm clear of the furniture and turn toward the parking spot."""

        robot = world.robot
        self.targets["lift"] = world.find(self.object_id).position[2] + CLEARANCE - GRASP_HEIGHT_ABOVE_LIFT
        stance = self.stance(world)
        if math.hypot(stance[0] - robot.x, stance[1] - robot.y) < STANCE_TOLERANCE:
            return True

        heading = math.atan2(stance[1] - robot.y, stance[0] - robot.x)
        self.wheels = turn_wheels(robot, heading)

        return abs(angle_difference(heading, robot.yaw)) < FACING_TOLERANCE

    def do_drive(self, world: WorldState) -> bool:
        """Drive to the parking spot next to the object."""

        robot = world.robot
        stance = self.stance(world)
        self.wheels = drive_wheels(robot, stance)

        return math.hypot(stance[0] - robot.x, stance[1] - robot.y) < STANCE_TOLERANCE

    def do_face_side(self, world: WorldState) -> bool:
        """Turn so the arm points toward the object."""

        self.wheels = turn_wheels(world.robot, self.side_yaw)

        return abs(angle_difference(self.side_yaw, world.robot.yaw)) < SIDE_TOLERANCE

    def do_align(self, world: WorldState) -> bool:
        """Roll forward or back until the arm lines up with the object."""

        robot = world.robot
        forward = (math.cos(robot.yaw), math.sin(robot.yaw))
        along = self.offset_to_object(world, forward)
        self.wheels = roll_wheels(along)

        return abs(along) < ALIGN_TOLERANCE

    def do_raise(self, world: WorldState) -> bool:
        """Wait until the lift has reached the height above the object."""

        return self.stands_still(world.robot.lift)

    def do_reach(self, world: WorldState) -> bool:
        """Extend the arm until the grasp point is right above the object."""

        if self.just_started(world):
            self.targets["arm"] += self.offset_to_object(world, self.approach)

        return self.stands_still(world.robot.arm)

    def do_lower(self, world: WorldState) -> bool:
        """Lower the open gripper around the object."""

        if self.just_started(world):
            self.targets["lift"] += world.find(self.object_id).position[2] - world.robot.grasp_point[2]

        return self.stands_still(world.robot.lift)

    def do_close(self, world: WorldState) -> bool:
        """Close the gripper and give the fingers time to grip."""

        self.targets["gripper"] = GRIPPER_CLOSED

        return world.time - self.step_started > GRIP_SECONDS

    def do_pick_up(self, world: WorldState) -> bool:
        """Lift the object up."""

        if self.just_started(world):
            self.targets["lift"] += PICK_UP_HEIGHT

        return self.stands_still(world.robot.lift)

    # Helpers.

    def stance(self, world: WorldState) -> tuple[float, float]:
        """Return where the robot's center should park: beside the object, at a comfortable arm's length."""

        x, y, _ = world.find(self.object_id).position
        reach = ARM_REACH_RETRACTED + STANCE_ARM_EXTENSION

        return x - self.approach[0] * reach, y - self.approach[1] * reach

    def offset_to_object(self, world: WorldState, direction: tuple[float, float]) -> float:
        """Return how far the object is from the grasp point, measured along a level direction."""

        object_x, object_y, _ = world.find(self.object_id).position
        grasp_x, grasp_y, _ = world.robot.grasp_point

        return (object_x - grasp_x) * direction[0] + (object_y - grasp_y) * direction[1]

    def just_started(self, world: WorldState) -> bool:
        """Tell whether this is the first call of the current step."""

        return self.step_started == world.time and self.last_value is None

    def stands_still(self, value: float) -> bool:
        """Tell whether a joint has stopped moving, which means its move is finished.

        Targets are changed by the distance still to go rather than set to an exact value,
        because the lift settles a little below its target under its own weight.
        """

        moving = self.last_value is None or abs(value - self.last_value) > STILL_DISTANCE
        self.still_calls = 0 if moving else self.still_calls + 1
        self.last_value = value

        return self.still_calls >= STILL_CALLS
