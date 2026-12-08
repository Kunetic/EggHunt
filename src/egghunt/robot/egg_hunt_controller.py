"""The egg hunt: fetch each egg and drop it in the basket.

This file shows only the flow. Each state lives in its own file in robot/states/.
The Stretch's arm reaches out to its right, so for every pick-up and drop the robot
parks beside the spot, turns its side to it and lines up, before using the arm.
While driving, the gripper is folded in over the base.
If the egg slips out of the hand, or the grip misses it, the robot pulls its arm back
and tries again, as long as the egg is still up on a surface.
A shut door on the way is opened with the arm: press its lever down, push the leaf open, and drive on
through it (see opening_door).
"""

from egghunt.prefabs.basket import HEIGHT as BASKET_HEIGHT
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.state_machine import FAILED, FINISHED, Flow, StateMachine
from egghunt.robot.states.aim_at import AimAt
from egghunt.robot.states.check_door import CheckDoor
from egghunt.robot.states.check_dropped_egg import CheckDroppedEgg
from egghunt.robot.states.check_grip import CheckGrip
from egghunt.robot.states.choose_egg import ChooseEgg
from egghunt.robot.states.drive_to import DriveTo
from egghunt.robot.states.face_side import FaceSide
from egghunt.robot.states.line_up import LineUp
from egghunt.robot.states.move_arm import MoveArm
from egghunt.robot.states.move_lift import MoveLift
from egghunt.robot.states.press_lever import PressLever
from egghunt.robot.states.set_pose import SetPose
from egghunt.robot.states.targets import (
    basket_position,
    beside,
    egg_position,
    fixed,
    height_above,
    lever_position,
    raised_by,
    reach_to,
)
from egghunt.robot.stretch_geometry import (
    ARM_MAX,
    GRASP_ABOVE_LIFT,
    GRIPPER_CLOSED_POSE,
    GRIPPER_OPENED,
    LIFT_MIN_FOR_STOWING,
    WRIST_STOWED,
    WRIST_STRAIGHT,
)
from egghunt.task.egg_reach import EggTarget
from egghunt.world.world_events import DROPPED

DRIVING_HEIGHT = LIFT_MIN_FOR_STOWING + 0.05 + GRASP_ABOVE_LIFT  # Grasp point height while driving empty-handed.
CLEARANCE = 0.08  # Meters the gripper stays above the egg while reaching over it.
GRIP_DEPTH = 0.02  # Meters past the egg's middle to reach, so the egg sits deep in the hand and can't squeeze out.
PICK_UP_HEIGHT = 0.15  # Meters the egg is lifted off the table.
# Meters above the basket's rim to let go of the egg. The gripper's body hangs about 6 cm
# below the grasp point and can't fit in the basket, so this keeps it 1 cm clear of the rim.
DROP_HEIGHT = 0.07
WRIST_SECONDS = 2.5  # Time for the wrist to fold in or out.
GRIP_SECONDS = 1.5  # Time for the fingers to close firmly or open.
RISE_AFTER_DROP = 0.1  # Meters the hand rises after losing the egg, to pull back clear of the table.
LEVER_CLEARANCE = 0.06  # Meters the hand stays above a door's lever while reaching over it.
# Meters below the lever's resting height the hand aims for while pressing it. The lift pushes harder the further
# it's held above its target, so this lies well below where the latch lets go, about 6 cm down.
LEVER_PRESS = 0.2
# Meters per second the arm pushes a door open at: slowly, since the push leans the robot back on its wheels.
DOOR_PUSH_SPEED = 0.05
LEVER_PAST = 0.03  # Meters past the lever's middle to reach, so the fingertips come down on it, not in front of it.
retracted = fixed(0.0)
above_rim = height_above(basket_position, BASKET_HEIGHT + DROP_HEIGHT)


def hunt_flow() -> Flow:
    """Return the egg hunt's flow, with new states, so every hunt has its own."""

    return {
        # Pick the next egg, or stop when all are in the basket.
        "choose_egg": (ChooseEgg(), {"found": "get_ready", "none_left": FINISHED}),
        # Raise the lift so the gripper can fold in over the base, then drive beside the egg.
        "get_ready": (MoveLift(fixed(DRIVING_HEIGHT)), {"done": "stow_to_drive"}),
        "stow_to_drive": (SetPose(WRIST_STOWED, WRIST_SECONDS), {"done": "drive_to_egg"}),
        "drive_to_egg": (DriveTo(beside(egg_position)), {"done": "face_egg", "door": "door_to_egg"}),
        **opening_door("door_to_egg", back_to="drive_to_egg", empty_handed=True),
        "face_egg": (FaceSide(), {"done": "line_up_with_egg"}),
        "line_up_with_egg": (LineUp(egg_position), {"done": "raise_above_egg"}),
        # Unfold the gripper above the egg, reach over it, lower around it and grip.
        "raise_above_egg": (MoveLift(height_above(egg_position, CLEARANCE)), {"done": "unstow_above_egg"}),
        "unstow_above_egg": (SetPose(WRIST_STRAIGHT, WRIST_SECONDS), {"done": "reach_over_egg"}),
        "reach_over_egg": (MoveArm(reach_to(egg_position, GRIP_DEPTH)), {"done": "lower_to_egg"}),
        "lower_to_egg": (MoveLift(height_above(egg_position, 0.0)), {"done": "grip_egg"}),
        "grip_egg": (SetPose(GRIPPER_CLOSED_POSE, GRIP_SECONDS), {"done": "check_grip"}),
        "check_grip": (CheckGrip(), {"holding": "lift_egg", "empty": "egg_dropped"}),
        # Carry the egg to the basket; if it slips out on the way, these states hand over to egg_dropped.
        **carrying(
            {
                # Lift the egg, pull it in and fold it in over the base.
                "lift_egg": (MoveLift(height_above(egg_position, PICK_UP_HEIGHT)), {"done": "retract_with_egg"}),
                "retract_with_egg": (MoveArm(retracted), {"done": "stow_with_egg"}),
                "stow_with_egg": (SetPose(WRIST_STOWED, WRIST_SECONDS), {"done": "aim_at_basket"}),
                # Drive beside the basket, straight across from where the robot is.
                "aim_at_basket": (AimAt(basket_position), {"done": "drive_to_basket"}),
                "drive_to_basket": (
                    DriveTo(beside(basket_position)),
                    {"done": "face_basket", "door": "door_to_basket"},
                ),
                **opening_door("door_to_basket", back_to="drive_to_basket", empty_handed=False),
                "face_basket": (FaceSide(), {"done": "line_up_with_basket"}),
                "line_up_with_basket": (LineUp(basket_position), {"done": "unstow_at_basket"}),
                # Unfold, lower to just above the rim and reach over the basket.
                "unstow_at_basket": (SetPose(WRIST_STRAIGHT, WRIST_SECONDS), {"done": "lower_to_basket"}),
                "lower_to_basket": (MoveLift(above_rim), {"done": "reach_over_basket"}),
                "reach_over_basket": (MoveArm(reach_to(basket_position)), {"done": "release_egg"}),
            }
        ),
        # Let go of the egg and pull the arm back in.
        "release_egg": (SetPose(GRIPPER_OPENED, GRIP_SECONDS), {"done": "retract_from_basket"}),
        "retract_from_basket": (MoveArm(retracted), {"done": "choose_egg"}),
        # The egg is lost from the hand: open it, raise it clear, pull the arm in, then try again or give up.
        "egg_dropped": (SetPose(GRIPPER_OPENED, GRIP_SECONDS), {"done": "raise_after_drop"}),
        "raise_after_drop": (MoveLift(raised_by(RISE_AFTER_DROP)), {"done": "retract_after_drop"}),
        "retract_after_drop": (MoveArm(retracted), {"done": "check_dropped_egg"}),
        "check_dropped_egg": (CheckDroppedEgg(), {"on_surface": "stow_to_drive", "lost": FAILED}),
    }


def opening_door(name: str, back_to: str, empty_handed: bool) -> Flow:
    """Return the states that open the memory's door, starting with the state called name, then go back_to.

    The robot stands beside the lever, on the side the door is pushed open from. It turns its arm toward the door,
    lines up with the lever, reaches over it with the gripper closed, and presses it down until the latch lets go.
    With the lever held down it pushes the leaf open with the arm, then lifts off and folds the arm in.
    Empty-handed, the gripper closes to press and opens again after; holding an egg, it stays closed on it.
    """

    reach_pose = {**WRIST_STRAIGHT, **(GRIPPER_CLOSED_POSE if empty_handed else {})}
    stow_pose = {**WRIST_STOWED, **(GRIPPER_OPENED if empty_handed else {})}

    def step(part: str) -> str:
        return f"{name}_{part}"

    return {
        name: (FaceSide(), {"done": step("line_up_with_lever")}),
        step("line_up_with_lever"): (LineUp(lever_position), {"done": step("raise_above_lever")}),
        step("raise_above_lever"): (
            MoveLift(height_above(lever_position, LEVER_CLEARANCE)),
            {"done": step("unstow_at_door")},
        ),
        step("unstow_at_door"): (SetPose(reach_pose, WRIST_SECONDS), {"done": step("reach_over_lever")}),
        step("reach_over_lever"): (MoveArm(reach_to(lever_position, LEVER_PAST)), {"done": step("press_lever")}),
        step("press_lever"): (
            PressLever(height_above(lever_position, -LEVER_PRESS)),
            {"unlatched": step("push_door"), "missed": FAILED},
        ),
        step("push_door"): (MoveArm(fixed(ARM_MAX), DOOR_PUSH_SPEED), {"done": step("check_door")}),
        step("check_door"): (CheckDoor(), {"open": step("lift_off_lever"), "stuck": FAILED}),
        # Back up to the height it reached over the lever at, so pulling the arm in doesn't catch the lever.
        step("lift_off_lever"): (
            MoveLift(height_above(lever_position, LEVER_CLEARANCE)),
            {"done": step("retract_from_door")},
        ),
        step("retract_from_door"): (MoveArm(retracted), {"done": step("stow_after_door")}),
        step("stow_after_door"): (SetPose(stow_pose, WRIST_SECONDS), {"done": back_to}),
    }


def carrying(flow: Flow) -> Flow:
    """Make every state in a part of the flow also listen for the egg dropping out of the hand."""

    return {name: (state, {**next_states, DROPPED: "egg_dropped"}) for name, (state, next_states) in flow.items()}


def make_egg_hunt(eggs: list[EggTarget], basket_id: str) -> StateMachine:
    """Make a state machine that fetches the eggs in order and drops them in the basket."""

    memory = HuntMemory(
        eggs_left=[egg.egg_id for egg in eggs],
        approaches={egg.egg_id: egg.approach for egg in eggs},
        basket_id=basket_id,
    )

    return StateMachine(hunt_flow(), "choose_egg", memory)
