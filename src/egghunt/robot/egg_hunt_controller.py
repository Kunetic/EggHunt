"""The egg hunt: fetch each egg and drop it in the basket.

This file shows only the flow. Each state lives in its own file in robot/states/.
The Stretch's arm reaches out to its right, so for every pick-up and drop the robot
parks beside the spot, turns its side to it and lines up, before using the arm.
While driving, the gripper is folded in over the base.
If the egg slips out of the hand, or the grip misses it, the robot pulls its arm back
and tries again, as long as the egg is still up on a surface.
A shut door on the way is opened with the arm: press its lever down, push the leaf open, and drive on
through it (see opening_door).
An egg in a drawer is fetched from the drawer's front: the robot grips the drawer's handle and pulls the drawer
open, picks the egg from above, and bumps the drawer shut again before leaving, since it can't turn on the spot
beside an open drawer (see fetching_from_drawer).
"""

from egghunt.prefabs.basket import HEIGHT as BASKET_HEIGHT
from egghunt.prefabs.egg import EGG_RADIUS
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.state_machine import FAILED, FINISHED, Flow, StateMachine
from egghunt.robot.states.aim_at import AimAt
from egghunt.robot.states.check_door import CheckDoor
from egghunt.robot.states.check_drawer import CheckDrawer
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
    drawer_front,
    egg_position,
    fixed,
    furniture_face,
    grip_spot,
    height_above,
    highest,
    lever_position,
    no_further_than,
    pulled_open,
    raised_by,
    reach_from_grasp,
    reach_to,
    shorter,
    shut_grip_spot,
)
from egghunt.robot.states.where_is_egg import WhereIsEgg
from egghunt.robot.stretch_geometry import (
    ARM_MAX,
    DOWN_GRASP_ABOVE_LIFT,
    GRASP_ABOVE_LIFT,
    GRIPPER_CLOSED_POSE,
    GRIPPER_OPENED,
    LIFT_MIN_FOR_STOWING,
    TURNED_FORWARD_REACH,
    TURNED_SIDE_REACH,
    WRIST_DOWN,
    WRIST_STOWED,
    WRIST_STRAIGHT,
    WRIST_TURNED,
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
# Fetching from a drawer. Heights are of the grasp point; pointing down, it's at the fingertips.
DRAWER_GRIP_EXTENSION = 0.435  # Meters the arm is out when it grips the handle, which sets where the robot parks.
HANDLE_GRIP_OPEN = {"gripper": 0.02}  # Fingertips about 3 cm above and below the grasp point, around a handle's bar.
HANDLE_GRIP_CLOSED = {"gripper": -0.02}  # Squeeze the bar as hard as the fingers go.
# Meters short of a handle's bar the hand stops before lowering to it: the gripper's body sticks out about 4.5 cm.
HANDLE_APPROACH_GAP = 0.07
DRAWER_PULL_SHORT = 0.02  # Meters short of all the way out to pull a drawer, so it doesn't bang into its stop.
DRAWER_PULL_SPEED = 0.05  # Meters per second the arm pulls a drawer open at.
FOLD_HEIGHT = 0.26  # The lowest height to point the gripper down at, or pull the arm in at: clear of the base.
DRAWER_CLEARANCE = 0.04  # Meters the fingertips, or a held egg, stay above the top of the drawer's front.
DRAWER_GRIP_OPEN = {"gripper": 0.01}  # Open the fingers about 6 cm to each side of the egg, to miss the drawer's sides.
# Meters out in front of the furniture to bring the hand down into a drawer at, and lift it out at: pointing down,
# the gripper's body sticks out about 9 cm past the grasp point, and would catch the handle of the drawer above.
DESCENT_OUT = 0.17
DRAWER_REACH_SPEED = 0.05  # Meters per second the open fingers slide in around an egg in a drawer.
# Meters below an egg's middle to bring the grasp point, pointing down: the fingertips' pads reach about 5 cm up from
# it, so they then hold the egg around its middle, not by its top. It leaves them about 7 mm above the drawer's bottom.
DRAWER_GRIP_BELOW = 0.015
EGG_LIFT_IN_DRAWER = 0.02  # Meters a gripped egg is lifted off the drawer's bottom before it's moved.
PUSH_GAP = 0.075  # Meters in front of the drawer's front the hand comes down at before pushing the drawer shut.
PUSH_BELOW_TOP = 0.08  # Meters below the drawer front's top the held egg is pushed at, above the handle's bar.
# Meters in front of the furniture the grasp point stops at, pushing the drawer shut: the wrist, which pushes,
# sticks out about 5 cm past it.
PUSH_STOP = 0.057
DRAWER_PUSH_SPEED = 0.05  # Meters per second the arm pushes a drawer shut at.
retracted = fixed(0.0)
above_rim = height_above(basket_position, BASKET_HEIGHT + DROP_HEIGHT)
drawer_stance = beside(shut_grip_spot, DRAWER_GRIP_EXTENSION, TURNED_SIDE_REACH, TURNED_FORWARD_REACH)


def hunt_flow() -> Flow:
    """Return the egg hunt's flow, with new states, so every hunt has its own."""

    return {
        # Pick the next egg, or stop when all are in the basket.
        "choose_egg": (ChooseEgg(), {"found": "get_ready", "none_left": FINISHED}),
        # Raise the lift so the gripper can fold in over the base, then drive beside the egg.
        "get_ready": (MoveLift(fixed(DRIVING_HEIGHT)), {"done": "stow_to_drive"}),
        "stow_to_drive": (SetPose(WRIST_STOWED, WRIST_SECONDS), {"done": "where_is_egg"}),
        "where_is_egg": (
            WhereIsEgg(drawer_stance),
            {"on_top": "drive_to_egg", "in_drawer": "drive_to_drawer", "beside_open_drawer": "face_drawer"},
        ),
        **fetching_from_drawer(),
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


def fetching_from_drawer() -> Flow:
    """Return the states that fetch the egg from the memory's drawer, ending with the egg held, at driving height.

    The robot parks in front of the drawer with its hand turned to point along the drawer's front. When the drawer
    is shut, it grips the handle's bar from above and below and pulls the drawer open with the arm. Then it points
    the hand down, brings it down into the drawer in front of the egg, slides the fingers in around the egg and
    grips it. It lifts the egg out the same way, turns the hand again and bumps the drawer shut with its wrist,
    while the egg, held a little further back, stays clear of the drawer.
    """

    def down(height) -> MoveLift:
        return MoveLift(height, DOWN_GRASP_ABOVE_LIFT)

    above_drawer = height_above(drawer_front, DRAWER_CLEARANCE)
    descent = reach_from_grasp(furniture_face, -DESCENT_OUT)

    return {
        "drive_to_drawer": (DriveTo(drawer_stance), {"done": "face_drawer", "door": "door_to_drawer"}),
        **opening_door("door_to_drawer", back_to="drive_to_drawer", empty_handed=True),
        "face_drawer": (FaceSide(), {"done": "check_drawer"}),
        "check_drawer": (
            CheckDrawer(),
            {"shut": "turn_hand_to_handle", "open": "raise_over_drawer", "too_deep": FAILED},
        ),
        # Turn the hand along the drawer's front, line up with the handle, reach toward it, lower to it and close
        # around its bar. Turned, the hand is far from the arm, so it's lined up from where it really is.
        "turn_hand_to_handle": (
            SetPose({**WRIST_TURNED, **HANDLE_GRIP_OPEN}, WRIST_SECONDS),
            {"done": "line_up_with_handle"},
        ),
        "line_up_with_handle": (LineUp(grip_spot, from_grasp=True), {"done": "reach_toward_handle"}),
        "reach_toward_handle": (
            MoveArm(reach_from_grasp(grip_spot, -HANDLE_APPROACH_GAP)),
            {"done": "lower_to_handle"},
        ),
        "lower_to_handle": (MoveLift(height_above(grip_spot, 0.0)), {"done": "reach_around_handle"}),
        "reach_around_handle": (MoveArm(reach_from_grasp(grip_spot)), {"done": "grip_handle"}),
        "grip_handle": (SetPose(HANDLE_GRIP_CLOSED, GRIP_SECONDS), {"done": "pull_drawer"}),
        # Pull the drawer open, let go of the handle and back away from it.
        "pull_drawer": (MoveArm(pulled_open(DRAWER_PULL_SHORT), DRAWER_PULL_SPEED), {"done": "check_pulled"}),
        "check_pulled": (CheckDrawer(), {"open": "let_go_of_handle", "shut": FAILED, "too_deep": FAILED}),
        "let_go_of_handle": (SetPose(HANDLE_GRIP_OPEN, GRIP_SECONDS), {"done": "back_off_from_handle"}),
        "back_off_from_handle": (
            MoveArm(reach_from_grasp(grip_spot, -HANDLE_APPROACH_GAP)),
            {"done": "raise_over_drawer"},
        ),
        # Raise the hand so that, pointing down, it's above the drawer, and point it down.
        "raise_over_drawer": (down(highest(above_drawer, fixed(FOLD_HEIGHT))), {"done": "straighten_over_drawer"}),
        "straighten_over_drawer": (SetPose(WRIST_STRAIGHT, WRIST_SECONDS), {"done": "point_down_over_drawer"}),
        "point_down_over_drawer": (
            SetPose({**WRIST_DOWN, **DRAWER_GRIP_OPEN}, WRIST_SECONDS),
            {"done": "line_up_with_drawer_egg"},
        ),
        # Come down into the drawer in front of the egg, clear of the drawer above, slide in around it and grip it.
        "line_up_with_drawer_egg": (LineUp(egg_position, from_grasp=True), {"done": "reach_over_drawer"}),
        "reach_over_drawer": (
            MoveArm(shorter(reach_from_grasp(egg_position), descent)),
            {"done": "lower_into_drawer"},
        ),
        "lower_into_drawer": (
            down(height_above(egg_position, -DRAWER_GRIP_BELOW)),
            {"done": "reach_around_drawer_egg"},
        ),
        "reach_around_drawer_egg": (
            MoveArm(reach_from_grasp(egg_position), DRAWER_REACH_SPEED),
            {"done": "grip_drawer_egg"},
        ),
        "grip_drawer_egg": (SetPose(GRIPPER_CLOSED_POSE, GRIP_SECONDS), {"done": "check_drawer_grip"}),
        "check_drawer_grip": (CheckGrip(), {"holding": "lift_egg_off_bottom", "empty": "egg_dropped"}),
        **carrying(
            {
                # Lift the egg a little, bring it out to where the hand came down, and lift it out of the drawer.
                "lift_egg_off_bottom": (MoveLift(raised_by(EGG_LIFT_IN_DRAWER)), {"done": "bring_egg_out"}),
                "bring_egg_out": (MoveArm(no_further_than(descent), DRAWER_REACH_SPEED), {"done": "lift_egg_out"}),
                "lift_egg_out": (
                    down(height_above(drawer_front, EGG_RADIUS + DRAWER_CLEARANCE)),
                    {"done": "pull_egg_in"},
                ),
                # Pull the arm in, turn the hand along the drawer's front again, and bump the drawer shut with the wrist.
                "pull_egg_in": (MoveArm(retracted), {"done": "straighten_with_drawer_egg"}),
                "straighten_with_drawer_egg": (SetPose(WRIST_STRAIGHT, WRIST_SECONDS), {"done": "turn_hand_to_push"}),
                "turn_hand_to_push": (SetPose(WRIST_TURNED, WRIST_SECONDS), {"done": "reach_toward_drawer_front"}),
                "reach_toward_drawer_front": (
                    MoveArm(reach_from_grasp(drawer_front, -PUSH_GAP)),
                    {"done": "lower_to_push"},
                ),
                "lower_to_push": (MoveLift(height_above(drawer_front, -PUSH_BELOW_TOP)), {"done": "push_drawer_shut"}),
                "push_drawer_shut": (
                    MoveArm(reach_from_grasp(furniture_face, -PUSH_STOP), DRAWER_PUSH_SPEED),
                    {"done": "rise_from_drawer"},
                ),
                # Rise to driving height and pull the arm in; stow_with_egg folds the egg in.
                "rise_from_drawer": (
                    MoveLift(highest(raised_by(0.0), fixed(DRIVING_HEIGHT))),
                    {"done": "retract_from_drawer"},
                ),
                "retract_from_drawer": (MoveArm(retracted), {"done": "stow_with_egg"}),
            }
        ),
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
        drawers={egg.egg_id: egg.drawer for egg in eggs if egg.drawer},
    )

    return StateMachine(hunt_flow(), "choose_egg", memory)
