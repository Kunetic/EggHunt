"""The egg hunt: fetch the eggs and collect them in the robot's basket.

This file shows only the flow. Each state lives in its own file in robot/states/.
The Stretch's arm reaches out to its right, so for every pick-up the robot
parks beside the spot, turns its side to it and lines up, before using the arm.
While driving, the gripper is folded in over the base. The robot collects the eggs in its own basket, on the back
of the base: it sets each egg down there right after picking it (see putting_egg_in_robot_basket), so the hand is
free again, and the hunt ends once all eggs are in.
If the egg slips out of the hand, or the grip misses it, the robot pulls its arm back
and tries again, as long as the egg is still up on a surface. When it gives up on an egg, it goes on with the
others, and the hunt fails in the end.
A shut door on the way is opened facing it: press its lever down with the hand, push the leaf a little open by
rolling into it, and drive on through it (see opening_door). A door that opens toward the robot is pulled open in two
stages: by its lever to a little open, then by its leaf's free edge, the hand hooked behind the leaf. Hinged on the
robot's left, the robot faces the door, backs up and swings round with the hand hooked, until the arm can push it wide
open, and backs through (see pulling_door). Hinged on its right, the robot stands sideways to the door, pulls the edge
in with the arm, sweeps the leaf open turning on the spot, pushes it wide and drives through (see
pulling_door_sideways).
An egg in a drawer is fetched from the drawer's front: the robot grips the drawer's handle and pulls the drawer
open, picks the egg from above, puts it in the robot's basket, and bumps the drawer shut again before leaving,
since it can't turn on the spot beside an open drawer (see fetching_from_drawer).
"""

import math

from egghunt.prefabs.egg import EGG_RADIUS
from egghunt.robot.door_crossing import lever_on_left
from egghunt.robot.door_pull import (
    FINGER_LENGTH,
    HOOK_GAP,
    LEAF_THICKNESS,
    SIDE_GRIP_IN,
    toward_spindle,
)
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.state_machine import FAILED, FINISHED, Flow, StateMachine
from egghunt.robot.states.back_off_hand import BackOffHand
from egghunt.robot.states.check_drawer import CheckDrawer
from egghunt.robot.states.check_dropped_egg import CheckDroppedEgg
from egghunt.robot.states.check_grip import CheckGrip
from egghunt.robot.states.check_robot_basket import CheckRobotBasket
from egghunt.robot.states.choose_door_hand import ChooseDoorHand
from egghunt.robot.states.choose_egg import ChooseEgg
from egghunt.robot.states.choose_pull_side import ChoosePullSide
from egghunt.robot.states.drive_to import DriveTo
from egghunt.robot.states.face_side import FaceSide
from egghunt.robot.states.give_up import GiveUp
from egghunt.robot.states.hold_hand import HoldHand
from egghunt.robot.states.hook_leaf_edge import HookLeafEdge
from egghunt.robot.states.leave_through_door import LeaveThroughDoor
from egghunt.robot.states.line_up import LineUp
from egghunt.robot.states.line_up_over_basket import LineUpOverBasket
from egghunt.robot.states.move_arm import MoveArm
from egghunt.robot.states.move_lift import MoveLift
from egghunt.robot.states.press_held_lever import KeepLeverDown, PressHeldLever, RollWithLever
from egghunt.robot.states.press_lever import PressLever
from egghunt.robot.states.pull_door_edge import PullDoorEdge
from egghunt.robot.states.pull_edge_with_arm import PullEdgeWithArm
from egghunt.robot.states.pull_lever import PullLever
from egghunt.robot.states.push_arm_out import PushArmOut
from egghunt.robot.states.reach_behind_leaf import ReachBehindLeaf
from egghunt.robot.states.roll_door_open import RollDoorOpen
from egghunt.robot.states.set_pose import SetPose
from egghunt.robot.states.settle_lift import SettleLift
from egghunt.robot.states.slack_arm import SlackArm
from egghunt.robot.states.step_aside import StepAside
from egghunt.robot.states.sweep_leaf_open import SweepLeafOpen
from egghunt.robot.states.swing_round import SwingRound
from egghunt.robot.states.targets import (
    NumberFn,
    beside,
    beyond_door,
    drawer_front,
    drop_spot,
    egg_position,
    fixed,
    furniture_face,
    grip_spot,
    height_above,
    highest,
    leaf_spot,
    lever_position,
    lowering_held_egg_to,
    no_further_than,
    past_lever,
    past_pull_lever,
    pull_lever_position,
    pulled_open,
    raised_by,
    reach_from_grasp,
    reach_to,
    roll_across_egg,
    shorter,
    shut_grip_spot,
)
from egghunt.robot.states.together import Together
from egghunt.robot.states.where_is_egg import WhereIsEgg
from egghunt.robot.stretch_geometry import (
    DOWN_GRASP_ABOVE_LIFT,
    DOWN_SIDE_REACH,
    GRASP_ABOVE_LIFT,
    GRIPPER_AJAR,
    GRIPPER_CLOSED_POSE,
    GRIPPER_HALF_OPEN,
    GRIPPER_OPENED,
    LIFT_MIN_FOR_STOWING,
    TURNED_FORWARD_REACH,
    TURNED_SIDE_REACH,
    WRIST_AHEAD,
    WRIST_AWAY_FROM_HANDLE,
    WRIST_DOWN,
    WRIST_FORWARD_LEFT,
    WRIST_OVER_BASKET,
    WRIST_STOWED,
    WRIST_STRAIGHT,
    WRIST_TILTED_STOWED,
    WRIST_TOWARD_HANDLE,
    WRIST_TURNED,
    WRIST_YAW_LOWEST,
)
from egghunt.task.egg_reach import EggTarget
from egghunt.world.world_events import DROPPED
from egghunt.world.world_state import WorldState

DRIVING_HEIGHT = LIFT_MIN_FOR_STOWING + 0.05 + GRASP_ABOVE_LIFT  # Grasp point height while driving empty-handed.
CLEARANCE = 0.08  # Meters the gripper stays above the egg while reaching over it.
GRIP_DEPTH = 0.02  # Meters past the egg's middle to reach, so the egg sits deep in the hand and can't squeeze out.
PICK_UP_HEIGHT = 0.15  # Meters the egg is lifted off the table.
WRIST_SECONDS = 2.5  # Time for the wrist to fold in or out.
GRIP_SECONDS = 1.5  # Time for the fingers to close firmly or open.
RISE_AFTER_DROP = 0.1  # Meters the hand rises after losing the egg, to pull back clear of the table.
LEVER_CLEARANCE = 0.06  # Meters the hand stays above a door's lever while rolling up to it.
# Meters past the lever, toward the door, the grasp point presses at: the lever then lies under the lower finger's
# smooth shank. Under the rubber tip, it can't slide along the tip as it turns down, and jams before the latch lets go.
LEVER_PAST = 0.03
# Meters below the lever's resting height the hand aims for while pressing it. The lift pushes harder the further
# it's held above its target, so this lies well below where the latch lets go, about 6 cm down.
LEVER_PRESS = 0.2
# Meters per second the hand comes down on a door's lever at: slowly, so the lever turns down smoothly under the hand
# instead of jolting it off.
LEVER_PRESS_SPEED = 0.03
# Open this far, the latch can't catch again, and the hand lets go of a door's lever. A lever on the robot's left
# turns away with the leaf, slides along the finger to its rubber tip and wedges there from about 3 degrees open, so
# it's let go early; one on its right stays on the finger, but let go that early, the hand, still holding the lever by
# friction, would pull the leaf back as the base settles, and the latch would catch again.
DOOR_AJAR_LEFT = math.radians(2.5)
DOOR_AJAR_RIGHT = math.radians(5)
DOOR_PUSHED_OPEN = math.radians(20)  # Open this far, the door is left for the robot's body to push on through.
# Pulling a door open, by its lever first. The hand grips the lever's bar from above and below, this far past its
# middle toward the door, since the grasp point lies at the fingertips' front and the pads sit behind it.
LEVER_GRIP_PAST = 0.025
PULL_PRESS_DROP = 0.065  # Meters the lift lowers to press a held lever down.
PULL_PRESS_ROLL = 0.6  # Radians the wrist rolls with a held lever as it presses it, so the fingers turn with the bar.
PULL_PRESS_SPEED = 0.02  # Meters per second the lift lowers at to press a held lever, and rises at to let it up.
# Open this far by its lever, the door is pulled on by its leaf's edge: the arm, pulling in as the lever swings toward
# the hinge, still has room for the reach round the edge.
PULLED_BY_LEVER = math.radians(25)
SLACKEN_SECONDS = 0.5  # Time the arm goes slack, the hand still on the lever, before the fingers open.
LET_GO_SECONDS = 3.0  # Time for the fingers to open slowly around the lever, so they don't knock the leaf.
PULL_BACK_OFF = 0.12  # Meters the hand backs away from the lever after letting go, clear of it.
HOOK_HEIGHT = 0.8  # The grasp point's height while hooked behind the leaf: below the levers, at 1 m.
EDGE_OUTSIDE = 0.04  # Meters outside the leaf's free edge the straight fingers pass it, on the way behind the leaf.
EDGE_FRONT = 0.12  # Meters in front of the leaf the hand reaches out past the edge.
PAST_HOOK = 0.03  # Meters further behind the leaf than the hook spot the straight fingers go before curling in.
EDGE_PULL_TURN_RATE = math.radians(4)  # Radians per second the robot turns at while pulling the leaf by its edge.
EDGE_PULL_TURN = math.radians(40)  # How far it turns while pulling by the edge, before it swings round.
SWING_TURN_RATE = math.radians(12)  # Radians per second it swings round at, its back to the doorway at the end.
PUSHED_WIDE = math.radians(85)  # Open this far, a pulled door is wide enough to back through.
PUSH_FURTHER = 0.1  # Meters the arm pushes on past PUSHED_WIDE, to leave the door well open.
PUSH_SPEED = 0.03  # Meters per second the arm pushes the leaf at.
# Pulling a door hinged on the robot's right open, standing sideways to it. The hand points along the arm, rolled to
# pinch the lever's bar from above and below; pressing the lever, the wrist rolls the other way than facing the door.
SIDE_HAND = {**WRIST_STRAIGHT, "wrist_roll": WRIST_TURNED["wrist_roll"]}
# Open this far by its lever, the door is pulled on by its leaf's edge; the arm is mostly pulled in before that, at
# about 19 degrees.
SIDE_PULLED_BY_LEVER = math.radians(25)
# Meters of arm left out when the pull by the lever stops: the arm then still has room to hold the hand still,
# against the leaf's pull, while letting the lever up.
SIDE_LEVER_ARM_KEEP = 0.08
# Meters along the robot's heading the hand may be off the lever's grip spot before reaching to it: the spot lies near
# the bar's tip, which the fingers slip off when pressing the lever, so the line-up is tighter than usual.
SIDE_LINE_UP_TOLERANCE = 0.003
# Meters the hand goes down at most, pressing the lever. The press stops as soon as the latch lets go, at about 30
# degrees, 5 cm down; the lift's target runs up to PressLever's 4 cm below the lift, so the goal lies deeper than that.
# Only with the lever on its stop, 45 degrees and 7 cm down, does the lift reach it: the hand then missed the latch.
SIDE_PRESS_DROP = 0.11
# How far the lever is pressed down, at least, before pulling the door by it: well past the 30 degrees where the latch
# lets go, so the lever, held a little less firmly while pulling, can't spring back up to where the latch catches.
SIDE_PRESS_TURN = math.radians(38)
# Meters behind the lever the hand is steered to while the arm pulls the door open by it: little, so the arm's target
# stays near the arm and pulls gently, rather than building up a big force that jolts when it gives.
SIDE_PULL_LEAD = 0.02
# Meters below the lift its target is set while the hand holds the lever down, pulling the door by it: enough that the
# lever doesn't spring up hard, little enough that it isn't pressed onto its stop, where the leaf drags. Once the door
# is open a little, the latch can't catch again anyway.
LEVER_HOLD_LEAD = 0.01
HOLD_STILL_SECONDS = 0.6  # Time the hand is held still on the lever before letting it up.
PAST_LEVER_END = 0.06  # Meters the hand backs along the lever, past its end, before lowering below it.
FINGERS_PAST_EDGE = 0.18  # Meters past the free edge the straight fingertips drive to, before reaching behind.
BAR_BEHIND = 0.08  # Meters behind the leaf's back face the gripper's bar reaches, at the free edge.
REACH_SPEED = 0.06  # Meters per second the arm extends at while reaching behind the leaf.
CURL_RATE = 0.6  # Radians per second the fingers turn in at, at most, while reaching behind the leaf.
ARM_PULL_SPEED = 0.025  # Meters per second the arm pulls the hooked edge in at: gently, the base held still.
ARM_PULL_UNTIL = math.radians(40)  # Open this far, the pull by the arm hands over to the sweep.
SWEEP_TURN_RATE = math.radians(12)  # Radians per second the robot turns at, sweeping the leaf open with the arm.
SWEEP_FROM_EDGE = 0.15  # Meters in from the free edge the hand pushes the leaf during the sweep.
SWEEP_BEHIND = 0.04  # Meters behind the leaf's back face the grasp point is steered to during the sweep.
PUSH_FROM_EDGE = 0.3  # Meters in from the free edge the straightened fingers push the leaf.
PUSH_LINE_UP_OUT = 0.1  # Meters in front of the leaf the hand lines up, before the fingers straighten.
STRAIGHTEN_SECONDS = 3.0  # Time for the fingers to turn straight, pushing the leaf on open.
# Fetching from a drawer. Heights are of the grasp point; pointing down, it's at the fingertips.
# Meters the arm is out when it grips the handle, which sets where the robot parks: far out, so the robot stands well
# clear of the drawer once it's open, with room left to push the drawer shut past where it grips (SHUT_PUSH_PAST,
# within ARM_MAX).
DRAWER_GRIP_EXTENSION = 0.48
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
DRAWER_REACH_SPEED = 0.05  # Meters per second the hand slides in over an egg in a drawer, and out with it.
# Meters below an egg's middle to bring the grasp point, pointing down: the fingertips' pads reach about 5 cm up from
# it, so they then hold the egg around its middle, not by its top. It leaves them about 7 mm above what the egg
# lies on, like the floor or a drawer's bottom.
DOWN_GRIP_BELOW = 0.015
# Meters below an egg's middle to bring the grasp point, pointing down, in a drawer. The fingers open only a little
# there (DRAWER_GRIP_OPEN), and so the rubber tips hang about 1.7 cm below the grasp point, lower than with the hand
# open wide: level with the egg's middle, they stay about 8 mm above the drawer's bottom, so they don't drag on it
# and push the drawer shut as the hand slides in. The pads reach about 5 cm up from the tips, around the egg's middle.
DRAWER_GRIP_BELOW = 0.0
DRAWER_HOVER = 0.08  # Meters above an egg's middle the hand, pointing down, stops before lowering around it.
EGG_LIFT_IN_DRAWER = 0.02  # Meters a gripped egg is lifted off the drawer's bottom before it's moved.
DRAWER_PUSH_SPEED = 0.05  # Meters per second the arm pushes a drawer shut at, by its handle.
# Meters past where the handle is with the drawer shut that the hand pushes toward: the bar slips a little in the
# fingers as it's pushed, so the push stops once the drawer is seen to be shut instead.
SHUT_PUSH_PAST = 0.03
# Meters out the arm stays at the end of pulling a drawer open: the hand comes back to the handle HANDLE_APPROACH_GAP
# short of its bar before rising to it, and with the arm all the way in, it would rise right under the bar instead.
SHUT_REACH_ROOM = HANDLE_APPROACH_GAP + 0.02
DRAWER_SHUT = 0.001  # Meters out a drawer may still be, to count as shut.
# Meters above the robot basket's floor the bottom of the egg comes down to before it's let go: dropped from
# higher up, the egg would bounce.
PLACING_GAP = 0.01
retracted = fixed(0.0)
drawer_stance = beside(shut_grip_spot, DRAWER_GRIP_EXTENSION, TURNED_SIDE_REACH, TURNED_FORWARD_REACH)
floor_stance = beside(egg_position, side_reach=DOWN_SIDE_REACH)


def hunt_flow() -> Flow:
    """Return the egg hunt's flow, with new states, so every hunt has its own."""

    return {
        # Pick the nearest egg to drive to, or stop when all are in the robot's basket.
        "choose_egg": (
            ChooseEgg(beside(egg_position), drawer_stance, floor_stance),
            {"found": "get_ready", "none_left": FINISHED, "gave_up": FAILED},
        ),
        # Raise the lift so the gripper can fold in over the base, then drive beside the egg.
        "get_ready": (MoveLift(fixed(DRIVING_HEIGHT)), {"done": "stow_to_drive"}),
        "stow_to_drive": (SetPose(WRIST_STOWED, WRIST_SECONDS), {"done": "where_is_egg"}),
        "where_is_egg": (
            WhereIsEgg(drawer_stance),
            {
                "on_top": "drive_to_egg",
                "on_floor": "drive_to_floor_egg",
                "in_drawer": "drive_to_drawer",
                "beside_open_drawer": "face_drawer",
            },
        ),
        **fetching_from_drawer(),
        **fetching_from_floor(),
        "drive_to_egg": (
            DriveTo(beside(egg_position)),
            {"done": "face_egg", "door": "door_to_egg", "pull_door": "pull_door_to_egg"},
        ),
        **opening_door("door_to_egg", back_to="drive_to_egg"),
        **pulling_door("pull_door_to_egg", back_to="drive_to_egg"),
        "face_egg": (FaceSide(), {"done": "line_up_with_egg"}),
        "line_up_with_egg": (LineUp(egg_position), {"done": "raise_above_egg"}),
        # Unfold the gripper above the egg, opening it all the way, reach over it, lower around it and grip.
        "raise_above_egg": (MoveLift(height_above(egg_position, CLEARANCE)), {"done": "unstow_above_egg"}),
        "unstow_above_egg": (SetPose({**WRIST_STRAIGHT, **GRIPPER_OPENED}, WRIST_SECONDS), {"done": "reach_over_egg"}),
        "reach_over_egg": (MoveArm(reach_to(egg_position, GRIP_DEPTH)), {"done": "lower_to_egg"}),
        "lower_to_egg": (MoveLift(height_above(egg_position, 0.0)), {"done": "grip_egg"}),
        "grip_egg": (SetPose(GRIPPER_CLOSED_POSE, GRIP_SECONDS), {"done": "check_grip"}),
        "check_grip": (CheckGrip(), {"holding": "lift_egg", "empty": "egg_dropped"}),
        # Lift the egg, then pull it in while folding it in over the base; if it slips out, hand over to egg_dropped.
        **carrying(
            {
                "lift_egg": (MoveLift(height_above(egg_position, PICK_UP_HEIGHT)), {"done": "stow_with_egg"}),
                "stow_with_egg": (
                    Together(MoveArm(retracted), SetPose(WRIST_STOWED, WRIST_SECONDS)),
                    {"done": "tilt_held_egg"},
                ),
            }
        ),
        # Set it down in the robot's basket, and go on with the next egg.
        **putting_egg_in_robot_basket(then="choose_egg"),
        # The egg is lost from the hand: open it, raise it clear, pull the arm in, then try again or give up.
        "egg_dropped": (SetPose(GRIPPER_OPENED, GRIP_SECONDS), {"done": "raise_after_drop"}),
        "raise_after_drop": (MoveLift(raised_by(RISE_AFTER_DROP)), {"done": "retract_after_drop"}),
        "retract_after_drop": (MoveArm(retracted), {"done": "check_dropped_egg"}),
        "check_dropped_egg": (
            CheckDroppedEgg(),
            {"on_surface": "stow_to_drive", "in_robot_basket": "choose_egg", "lost": "give_up"},
        ),
        "give_up": (GiveUp(), {"done": "choose_egg"}),
    }


def gripping_drawer_handle(then: str, prefix: str = "") -> Flow:
    """Return the states that grip the handle of the memory's drawer, starting with the state called
    prefix + "turn_hand_to_handle", then go on to then.

    The hand turns along the drawer's front, yawed a little toward the drawer to keep the wrist clear of it, lines up
    with the handle, reaches toward it while lowering to it, and closes around its bar. Turned, the hand is far from
    the arm, so it's lined up from where it really is.
    """

    def step(part: str) -> str:
        return f"{prefix}{part}"

    return {
        step("turn_hand_to_handle"): (
            SetPose({**WRIST_TOWARD_HANDLE, **HANDLE_GRIP_OPEN}, WRIST_SECONDS),
            {"done": step("line_up_with_handle")},
        ),
        step("line_up_with_handle"): (LineUp(grip_spot, from_grasp=True), {"done": step("reach_toward_handle")}),
        step("reach_toward_handle"): (
            Together(
                MoveArm(reach_from_grasp(grip_spot, -HANDLE_APPROACH_GAP)), MoveLift(height_above(grip_spot, 0.0))
            ),
            {"done": step("reach_around_handle")},
        ),
        step("reach_around_handle"): (MoveArm(reach_from_grasp(grip_spot)), {"done": step("grip_handle")}),
        step("grip_handle"): (SetPose(HANDLE_GRIP_CLOSED, GRIP_SECONDS), {"done": then}),
    }


def letting_go_of_drawer_handle(then: str, prefix: str = "") -> Flow:
    """Return the states that let go of the handle of the memory's drawer and back the hand away from it, starting
    with the state called prefix + "let_go_of_handle", then go on to then.

    The hand backs away by turning toward the arm: with a drawer pulled all the way out, the arm may be all the way in.
    """

    return {
        f"{prefix}let_go_of_handle": (
            SetPose(HANDLE_GRIP_OPEN, GRIP_SECONDS),
            {"done": f"{prefix}back_off_from_handle"},
        ),
        f"{prefix}back_off_from_handle": (SetPose(WRIST_AWAY_FROM_HANDLE, WRIST_SECONDS), {"done": then}),
    }


def putting_egg_in_robot_basket(then: str, prefix: str = "") -> Flow:
    """Return the states that set the egg in the hand down in the robot's basket, from the stowed pose, starting
    with the state called prefix + "tilt_held_egg", then fold the empty hand in and go on to then, once the egg
    is seen to lie in the basket.

    The basket is on the back of the base. To get there, the gripper tilts down, which takes it clear of the mast,
    and turns back over the basket. It tilts and moves the arm to bring the egg over a free spot (see drop_spot),
    and lowers it to just above the floor before letting go: dropped from higher up, the egg would bounce.
    """

    def step(part: str) -> str:
        return f"{prefix}{part}"

    lying_in_basket = height_above(drop_spot, EGG_RADIUS + PLACING_GAP)

    return {
        **carrying(
            {
                step("tilt_held_egg"): (
                    SetPose(WRIST_TILTED_STOWED, WRIST_SECONDS),
                    {"done": step("turn_egg_over_robot_basket")},
                ),
                step("turn_egg_over_robot_basket"): (
                    SetPose(WRIST_OVER_BASKET, WRIST_SECONDS),
                    {"done": step("line_up_egg_over_robot_basket")},
                ),
                step("line_up_egg_over_robot_basket"): (
                    LineUpOverBasket(drop_spot, holding=True),
                    {"done": step("set_egg_in_robot_basket")},
                ),
                step("set_egg_in_robot_basket"): (
                    MoveLift(lowering_held_egg_to(lying_in_basket), above_lift=None),
                    {"done": step("let_go_in_robot_basket")},
                ),
            }
        ),
        # Let go with the fingers a little open, then open them halfway, so an egg wedged between them on top of the
        # others stays behind when the hand rises. Opened all the way, they'd swing out against the basket's walls.
        # They open all the way above the next egg (see unstow_above_egg).
        step("let_go_in_robot_basket"): (SetPose(GRIPPER_AJAR, GRIP_SECONDS), {"done": step("open_over_robot_basket")}),
        step("open_over_robot_basket"): (
            SetPose(GRIPPER_HALF_OPEN, GRIP_SECONDS),
            {"done": step("rise_from_robot_basket")},
        ),
        step("rise_from_robot_basket"): (MoveLift(fixed(DRIVING_HEIGHT)), {"done": step("pull_in_from_robot_basket")}),
        step("pull_in_from_robot_basket"): (MoveArm(retracted), {"done": step("untilt_from_robot_basket")}),
        step("untilt_from_robot_basket"): (
            SetPose(WRIST_OVER_BASKET, WRIST_SECONDS),
            {"done": step("fold_from_robot_basket")},
        ),
        step("fold_from_robot_basket"): (
            SetPose(WRIST_TILTED_STOWED, WRIST_SECONDS),
            {"done": step("stow_from_robot_basket")},
        ),
        step("stow_from_robot_basket"): (SetPose(WRIST_STOWED, WRIST_SECONDS), {"done": step("check_robot_basket")}),
        step("check_robot_basket"): (CheckRobotBasket(), {"in_basket": then, "missed": "check_dropped_egg"}),
    }


def fetching_from_drawer() -> Flow:
    """Return the states that fetch the egg from the memory's drawer and put it in the robot's basket, then go on
    with the next egg.

    The robot parks in front of the drawer with its hand turned to point along the drawer's front. When the drawer
    is shut, it grips the handle's bar from above and below and pulls the drawer open with the arm. Then it points
    the hand down and brings it down into the drawer above the egg, or in front of it when the egg lies too close to
    the furniture for the drawer above, to just above the egg. It slides in over the egg, when it came down in front
    of it, rolls the hand so the fingers close across the egg's width, lowers around it and grips it. It lifts the egg out the same way. When the hand, coming down to the robot's basket, would land on the
    open drawer's front, the robot first rolls along the furniture, clear of it (see step_aside.py). It sets the egg
    down in the basket. Then, with the hand empty, it grips the handle again and pushes the drawer shut by it.
    """

    def drawer_is_shut(memory: HuntMemory, world: WorldState) -> bool:
        return world.find_drawer(memory.drawer_id).opening <= DRAWER_SHUT

    above_drawer = height_above(drawer_front, DRAWER_CLEARANCE)
    descent = reach_from_grasp(furniture_face, -DESCENT_OUT)

    return {
        "drive_to_drawer": (
            DriveTo(drawer_stance),
            {"done": "face_drawer", "door": "door_to_drawer", "pull_door": "pull_door_to_drawer"},
        ),
        **opening_door("door_to_drawer", back_to="drive_to_drawer"),
        **pulling_door("pull_door_to_drawer", back_to="drive_to_drawer"),
        "face_drawer": (FaceSide(), {"done": "check_drawer"}),
        "check_drawer": (
            CheckDrawer(),
            {"shut": "turn_hand_to_handle", "open": "raise_over_drawer", "too_deep": FAILED},
        ),
        # Grip the handle, pull the drawer open, let go of the handle and back away from it.
        **gripping_drawer_handle(then="pull_drawer"),
        "pull_drawer": (
            MoveArm(pulled_open(DRAWER_PULL_SHORT, SHUT_REACH_ROOM), DRAWER_PULL_SPEED),
            {"done": "check_pulled"},
        ),
        "check_pulled": (CheckDrawer(), {"open": "let_go_of_handle", "shut": FAILED, "too_deep": FAILED}),
        **letting_go_of_drawer_handle(then="raise_over_drawer"),
        # Raise the hand so that, pointing down, it's above the drawer, and straighten it. Then, all at once, point it
        # down, roll to line up with the egg and reach out to where the hand comes down into the drawer. Pointing
        # down, the hand comes in closer, so the reach follows it as it turns.
        "raise_over_drawer": (down(highest(above_drawer, fixed(FOLD_HEIGHT))), {"done": "straighten_over_drawer"}),
        "straighten_over_drawer": (SetPose(WRIST_STRAIGHT, WRIST_SECONDS), {"done": "reach_over_drawer"}),
        "reach_over_drawer": (
            Together(
                SetPose({**WRIST_DOWN, **DRAWER_GRIP_OPEN}, WRIST_SECONDS),
                LineUp(egg_position, from_grasp=True),
                MoveArm(shorter(reach_from_grasp(egg_position), descent), follow=True),
            ),
            {"done": "lower_into_drawer"},
        ),
        # Come down into the drawer above the egg, or in front of it when it lies close to the furniture, where the
        # drawer above would catch the hand, to just above the egg. Slide in over it there, clear of its top (no move
        # when the hand came down above it), roll the hand so the fingers close across the egg's width, whichever way
        # it lies, then lower around it and grip it.
        "lower_into_drawer": (down(height_above(egg_position, DRAWER_HOVER)), {"done": "reach_over_drawer_egg"}),
        "reach_over_drawer_egg": (
            MoveArm(reach_from_grasp(egg_position), DRAWER_REACH_SPEED),
            {"done": "roll_to_drawer_egg"},
        ),
        "roll_to_drawer_egg": (
            SetPose({"wrist_roll": roll_across_egg}, WRIST_SECONDS),
            {"done": "lower_to_drawer_egg"},
        ),
        "lower_to_drawer_egg": (
            down(height_above(egg_position, -DRAWER_GRIP_BELOW)),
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
                # Pull the arm in, then rise to driving height while folding the egg in over the base.
                "pull_egg_in": (MoveArm(retracted), {"done": "stow_drawer_egg"}),
                "stow_drawer_egg": (
                    Together(
                        MoveLift(highest(raised_by(0.0), fixed(DRIVING_HEIGHT))), SetPose(WRIST_STOWED, WRIST_SECONDS)
                    ),
                    {"done": "step_aside_from_drawer"},
                ),
                # Roll along the furniture until the hand, coming down to the basket, misses the open drawer.
                "step_aside_from_drawer": (
                    StepAside(),
                    {"done": "drawer_tilt_held_egg", "not_needed": "drawer_tilt_held_egg", "blocked": FAILED},
                ),
            }
        ),
        # Set the egg down in the robot's basket before shutting the drawer, so the hand is free to push. Shutting it
        # starts by lining up with the handle again, which rolls the robot back from where it stepped aside to.
        **putting_egg_in_robot_basket(then="shut_turn_hand_to_handle", prefix="drawer_"),
        # Grip the handle again and push the drawer all the way shut by it, then let go and back away from it.
        **gripping_drawer_handle(then="push_drawer_shut", prefix="shut_"),
        "push_drawer_shut": (
            MoveArm(reach_from_grasp(shut_grip_spot, SHUT_PUSH_PAST), DRAWER_PUSH_SPEED, until=drawer_is_shut),
            {"done": "shut_let_go_of_handle"},
        ),
        **letting_go_of_drawer_handle(then="rise_from_drawer", prefix="shut_"),
        # Rise to driving height, pull the arm in and fold the hand in, open for the next egg.
        "rise_from_drawer": (MoveLift(highest(raised_by(0.0), fixed(DRIVING_HEIGHT))), {"done": "retract_from_drawer"}),
        "retract_from_drawer": (MoveArm(retracted), {"done": "stow_after_drawer"}),
        "stow_after_drawer": (SetPose({**WRIST_STOWED, **GRIPPER_OPENED}, WRIST_SECONDS), {"done": "choose_egg"}),
    }


def opening_door(name: str, back_to: str) -> Flow:
    """Return the states that open the memory's door, starting with the state called name, then go back_to.

    The robot has parked in front of the door, on the side it's pushed open from (see door_crossing.lever_stance).
    It faces the door and points its closed hand at it: ahead for a lever on its right, or forward and to the left
    for one on its left. It reaches out beside the lever, rolls until the hand is right above it, and presses it down
    until the latch lets go. With the lever held down, it rolls on into the door until the latch can't catch again,
    lifts the hand off the lever and rolls on, pushing the door a little open with the hand: the hand is just ahead
    of the base, so the push leans the robot back onto its wide back and hardly tips it. Then it folds the hand in.
    It stands in the doorway by then, clear of the frame, so driving on, it goes straight ahead from there, and its
    body pushes the door the rest of the way (see door_crossing.plan_route).
    """

    def door_ajar(memory: HuntMemory, world: WorldState) -> float:
        return DOOR_AJAR_LEFT if lever_on_left(world.find_door(memory.door_id)) else DOOR_AJAR_RIGHT

    def step(part: str) -> str:
        return f"{name}_{part}"

    return {
        name: (FaceSide(), {"done": step("raise_above_lever")}),
        step("raise_above_lever"): (
            MoveLift(height_above(lever_position, LEVER_CLEARANCE)),
            {"done": step("choose_hand")},
        ),
        step("choose_hand"): (ChooseDoorHand(), {"right": step("point_ahead"), "left": step("point_forward_left")}),
        step("point_ahead"): (
            SetPose({**WRIST_AHEAD, **GRIPPER_CLOSED_POSE}, WRIST_SECONDS),
            {"done": step("reach_beside_lever")},
        ),
        step("point_forward_left"): (
            SetPose({**WRIST_FORWARD_LEFT, **GRIPPER_CLOSED_POSE}, WRIST_SECONDS),
            {"done": step("reach_beside_lever")},
        ),
        # Set the reach from where the hand really is, and roll until it's right above the lever.
        step("reach_beside_lever"): (MoveArm(reach_from_grasp(lever_position)), {"done": step("roll_to_lever")}),
        step("roll_to_lever"): (LineUp(past_lever(LEVER_PAST), from_grasp=True), {"done": step("press_lever")}),
        step("press_lever"): (
            PressLever(height_above(lever_position, -LEVER_PRESS), speed=LEVER_PRESS_SPEED),
            {"unlatched": step("roll_door_open"), "missed": FAILED},
        ),
        # Roll into the door with the lever held down until the latch can't catch again, then rise clear of the
        # lever and roll on, pushing the leaf with the fingertips: held down any longer, the lever turns away with the
        # leaf, slides along the finger to its rubber tip and wedges there.
        step("roll_door_open"): (RollDoorOpen(door_ajar), {"open": step("lift_off_lever"), "stuck": FAILED}),
        step("lift_off_lever"): (
            MoveLift(height_above(lever_position, LEVER_CLEARANCE)),
            {"done": step("push_door_open")},
        ),
        step("push_door_open"): (
            RollDoorOpen(fixed(DOOR_PUSHED_OPEN)),
            {"open": step("retract_from_door"), "stuck": FAILED},
        ),
        # Pull the arm in and fold the hand in, open again.
        step("retract_from_door"): (MoveArm(retracted), {"done": step("stow_after_door")}),
        step("stow_after_door"): (
            SetPose({**WRIST_STOWED, **GRIPPER_OPENED}, WRIST_SECONDS),
            {"done": back_to},
        ),
    }


def pulling_door(name: str, back_to: str) -> Flow:
    """Return the states that pull the memory's door open, starting with the state called name, then go back_to.

    The robot has parked on the side the door opens toward (see door_crossing.parking_for_pull). With the hinge on its
    right, it stands sideways to the door (see pulling_door_sideways). With the hinge on its left, it's parked in
    front of the door (see door_crossing.pull_stance). It faces the door and turns its hand to point at it, open. It reaches to the lever, grips its
    bar, presses it down and backs up, pulling the door a little open by it. It lets the lever up again while holding
    the hand still, and opens the fingers slowly with the arm slack, so the leaf isn't knocked back.
    Then it backs off, lowers the closed hand below the levers and reaches out past the leaf's free edge. It drives
    forward until the straight fingers are behind the leaf, and curls them in toward the hinge, hooking the edge.
    Hooked, it backs up while turning counterclockwise, pulling the leaf on by its edge, then swings round on the spot
    until its back is to the doorway: the hand drags the leaf further open on the way, while the wrist turns the
    fingers back to point ahead. The arm, reaching out toward the hinge's side behind the leaf now, pushes the door
    wide open. Then the robot folds the hand in and backs straight through the doorway.
    """

    def step(part: str) -> str:
        return f"{name}_{part}"

    lever_grip = past_pull_lever(LEVER_GRIP_PAST)
    pressed = {"wrist_roll": WRIST_TURNED["wrist_roll"] - PULL_PRESS_ROLL}
    edge_in_front = leaf_spot(-EDGE_OUTSIDE, EDGE_FRONT)
    edge_behind = leaf_spot(-EDGE_OUTSIDE, -LEAF_THICKNESS - HOOK_GAP - PAST_HOOK)

    return {
        name: (ChoosePullSide(), {"left": step("face_door"), "right": step("right")}),
        **pulling_door_sideways(step("right"), back_to),
        step("face_door"): (FaceSide(), {"done": step("raise_to_lever")}),
        # Grip the lever, press it down and pull the door a little open by it.
        step("raise_to_lever"): (MoveLift(height_above(pull_lever_position, 0.0)), {"done": step("point_at_lever")}),
        step("point_at_lever"): (
            SetPose({**WRIST_TURNED, **HANDLE_GRIP_OPEN}, WRIST_SECONDS),
            {"done": step("reach_to_lever")},
        ),
        step("reach_to_lever"): (MoveArm(reach_from_grasp(pull_lever_position)), {"done": step("roll_to_lever")}),
        step("roll_to_lever"): (LineUp(lever_grip, from_grasp=True), {"done": step("grip_lever")}),
        step("grip_lever"): (SetPose(HANDLE_GRIP_CLOSED, GRIP_SECONDS), {"done": step("press_lever")}),
        step("press_lever"): (
            Together(
                MoveLift(height_above(pull_lever_position, -PULL_PRESS_DROP), speed=PULL_PRESS_SPEED),
                SetPose(pressed, WRIST_SECONDS),
            ),
            {"done": step("pull_by_lever")},
        ),
        step("pull_by_lever"): (
            PullLever(lever_grip, fixed(PULLED_BY_LEVER)),
            {"open": step("let_lever_up"), "stuck": FAILED},
        ),
        # Let go of the lever without knocking the leaf.
        step("let_lever_up"): (
            HoldHand(
                Together(
                    MoveLift(height_above(pull_lever_position, 0.0), speed=PULL_PRESS_SPEED),
                    SetPose({"wrist_roll": WRIST_TURNED["wrist_roll"]}, WRIST_SECONDS),
                )
            ),
            {"done": step("slacken_arm")},
        ),
        step("slacken_arm"): (SlackArm(SetPose({}, SLACKEN_SECONDS)), {"done": step("let_go_of_lever")}),
        step("let_go_of_lever"): (SlackArm(SetPose(HANDLE_GRIP_OPEN, LET_GO_SECONDS)), {"done": step("back_off")}),
        # Hook the hand round the leaf's free edge.
        step("back_off"): (
            LineUp(past_pull_lever(LEVER_GRIP_PAST - PULL_BACK_OFF), from_grasp=True),
            {"done": step("lower_below_levers")},
        ),
        step("lower_below_levers"): (
            Together(MoveLift(fixed(HOOK_HEIGHT), above_lift=None), SetPose(GRIPPER_CLOSED_POSE, GRIP_SECONDS)),
            {"done": step("reach_past_edge")},
        ),
        step("reach_past_edge"): (
            Together(LineUp(edge_in_front, from_grasp=True), MoveArm(reach_from_grasp(edge_behind))),
            {"done": step("reach_behind_leaf")},
        ),
        step("reach_behind_leaf"): (
            Together(LineUp(edge_behind, from_grasp=True), MoveArm(reach_from_grasp(edge_behind))),
            {"done": step("hook_edge")},
        ),
        step("hook_edge"): (HookLeafEdge(), {"done": step("pull_by_edge")}),
        # Pull the leaf open by its edge, swing round with the back to the doorway and push the door wide open.
        step("pull_by_edge"): (
            PullDoorEdge(EDGE_PULL_TURN_RATE, EDGE_PULL_TURN),
            {"done": step("swing_round"), "stuck": FAILED},
        ),
        step("swing_round"): (SwingRound(SWING_TURN_RATE), {"done": step("push_wide_open")}),
        step("push_wide_open"): (
            PushArmOut(PUSHED_WIDE, PUSH_FURTHER, PUSH_SPEED),
            {"done": step("stow_at_door")},
        ),
        # Fold the hand in and back through the doorway.
        step("stow_at_door"): (
            Together(MoveArm(retracted), SetPose({**WRIST_STOWED, **GRIPPER_OPENED}, WRIST_SECONDS)),
            {"done": step("back_through")},
        ),
        step("back_through"): (LineUp(beyond_door), {"done": back_to}),
    }


def pulling_door_sideways(name: str, back_to: str) -> Flow:
    """Return the states that pull the memory's door open, hinged on the robot's right, starting with the state
    called name, then go back_to.

    The robot has parked sideways to the door, on the side it opens toward, facing along the doorway away from the
    hinge, its arm pointing at the lever (see door_crossing.side_pull_stance). It grips the lever with the fingers
    straight along the arm, presses it down and pulls the door a little open with the arm. It holds the hand still
    while letting the lever up, and opens the fingers slowly with the arm slack.
    Then it backs the hand off past the lever's end, lowers it below the levers and drives on until the straight
    fingers are past the leaf's free edge. Holding the base still, it reaches in behind the leaf, the fingers turning in
    toward the hinge as they clear the edge, and pulls the edge further open with the arm alone. Then it turns
    clockwise on the spot until it faces the door: the arm swings toward the hinge's side and sweeps the leaf open.
    It drives up to the leaf and straightens the fingers, which pushes the door wide open, folds the hand in, and backs
    away from the wall while turning toward the doorway, and drives on through it.
    """

    def step(part: str) -> str:
        return f"{name}_{part}"

    lever_grip = toward_spindle(past_pull_lever(LEVER_GRIP_PAST), SIDE_GRIP_IN)
    lever_spot = toward_spindle(pull_lever_position, SIDE_GRIP_IN)
    lever_height = height_above(pull_lever_position, 0.0)
    # Lined up with the fingers still square to the arm, the hand lands FINGER_LENGTH further in once they're straight.
    before_push = leaf_spot(PUSH_FROM_EDGE - FINGER_LENGTH, PUSH_LINE_UP_OUT)

    return {
        # Grip the lever, press it down and pull the door a little open by it.
        name: (FaceSide(), {"done": step("raise_to_lever")}),
        step("raise_to_lever"): (MoveLift(lever_height), {"done": step("point_at_lever")}),
        step("point_at_lever"): (SetPose({**SIDE_HAND, **HANDLE_GRIP_OPEN}, WRIST_SECONDS), {"done": step("line_up")}),
        step("line_up"): (
            LineUp(lever_spot, from_grasp=True, tolerance=SIDE_LINE_UP_TOLERANCE),
            {"done": step("reach_to_lever")},
        ),
        step("reach_to_lever"): (MoveArm(reach_from_grasp(lever_grip)), {"done": step("line_up_on_lever")}),
        # The hand drifts along the bar a little as the arm reaches out, toward the tip, which the fingers slip off
        # when pressing: line up again, the open fingers around the bar, before gripping it.
        step("line_up_on_lever"): (
            LineUp(lever_spot, from_grasp=True, tolerance=SIDE_LINE_UP_TOLERANCE),
            {"done": step("grip_lever")},
        ),
        step("grip_lever"): (SetPose(HANDLE_GRIP_CLOSED, GRIP_SECONDS), {"done": step("press_lever")}),
        # Press no harder than it takes to pull the latch: pressed harder, the fingers bend and slip off the bar.
        step("press_lever"): (
            PressHeldLever(
                PressLever(
                    height_above(pull_lever_position, -SIDE_PRESS_DROP), above_lift=None, speed=PULL_PRESS_SPEED
                ),
                lever_grip,
                SIDE_HAND["wrist_roll"],
                SIDE_PRESS_TURN,
            ),
            {"unlatched": step("pull_by_lever"), "missed": FAILED},
        ),
        step("pull_by_lever"): (
            KeepLeverDown(
                PullLever(
                    lever_grip,
                    fixed(SIDE_PULLED_BY_LEVER),
                    SIDE_LEVER_ARM_KEEP,
                    along_leaf_normal=True,
                    lead=SIDE_PULL_LEAD,
                    hold_heading=True,
                    as_held=True,
                ),
                SIDE_HAND["wrist_roll"],
                LEVER_HOLD_LEAD,
            ),
            {"open": step("hold_still"), "stuck": FAILED},
        ),
        # Let go of the lever without knocking the leaf.
        step("hold_still"): (
            KeepLeverDown(HoldHand(SetPose({}, HOLD_STILL_SECONDS)), SIDE_HAND["wrist_roll"], LEVER_HOLD_LEAD),
            {"done": step("settle_lift")},
        ),
        step("settle_lift"): (SettleLift(), {"done": step("let_lever_up")}),
        step("let_lever_up"): (
            HoldHand(
                Together(MoveLift(lever_height, speed=PULL_PRESS_SPEED), RollWithLever(SIDE_HAND["wrist_roll"])),
                firmly=True,
                on_turning_lever=True,
            ),
            {"done": step("settle_lift_on_lever")},
        ),
        # Aim the lift where it is, so the hand doesn't jump up or down as the fingers let go of the bar.
        step("settle_lift_on_lever"): (SettleLift(), {"done": step("slacken_arm")}),
        step("slacken_arm"): (SlackArm(SetPose({}, SLACKEN_SECONDS)), {"done": step("let_go_of_lever")}),
        step("let_go_of_lever"): (SlackArm(SetPose(HANDLE_GRIP_OPEN, LET_GO_SECONDS)), {"done": step("back_off")}),
        # Hook the gripper behind the leaf, past its free edge.
        step("back_off"): (BackOffHand(PULL_BACK_OFF, PAST_LEVER_END), {"done": step("lower_below_levers")}),
        step("lower_below_levers"): (
            Together(MoveLift(fixed(HOOK_HEIGHT), above_lift=None), SetPose({**SIDE_HAND, **GRIPPER_CLOSED_POSE}, 1.0)),
            {"done": step("past_edge")},
        ),
        step("past_edge"): (LineUp(leaf_spot(-FINGERS_PAST_EDGE, 0.0), from_grasp=True), {"done": step("hook_edge")}),
        step("hook_edge"): (
            ReachBehindLeaf(BAR_BEHIND, WRIST_YAW_LOWEST, REACH_SPEED, CURL_RATE),
            {"done": step("pull_by_edge"), "stuck": FAILED},
        ),
        # Pull the leaf open by its edge with the arm, then sweep it open turning to face the door, and push it wide.
        step("pull_by_edge"): (
            PullEdgeWithArm(ARM_PULL_SPEED, ARM_PULL_UNTIL, WRIST_YAW_LOWEST),
            {"done": step("sweep_open")},
        ),
        step("sweep_open"): (
            SweepLeafOpen(SWEEP_TURN_RATE, SWEEP_FROM_EDGE, SWEEP_BEHIND, WRIST_YAW_LOWEST),
            {"done": step("to_leaf")},
        ),
        step("to_leaf"): (LineUp(before_push, from_grasp=True), {"done": step("push_wide_open")}),
        step("push_wide_open"): (SetPose({"wrist_yaw": 0.0}, STRAIGHTEN_SECONDS), {"done": step("push_further")}),
        step("push_further"): (PushArmOut(PUSHED_WIDE, PUSH_FURTHER, PUSH_SPEED), {"done": step("fold_arm")}),
        # Fold the hand in and leave through the doorway.
        step("fold_arm"): (MoveArm(retracted), {"done": step("stow_at_door")}),
        step("stow_at_door"): (
            SetPose({**WRIST_STOWED, **GRIPPER_CLOSED_POSE}, WRIST_SECONDS),
            {"done": step("leave_through")},
        ),
        step("leave_through"): (LeaveThroughDoor(), {"done": back_to}),
    }


def fetching_from_floor() -> Flow:
    """Return the states that pick up the egg lying on the floor and put it in the robot's basket, then go on with
    the next egg.

    With the wrist straight, the hand can't come down to the floor, so it picks the egg up pointing down, like from
    a drawer. The robot parks beside the egg, raises the hand so that, pointing down, it's clear of the base, and
    straightens it. Then, all at once, it points the hand down, rolls to line up with the egg and reaches out over it.
    Pointing down, the hand comes in closer, so the reach follows it as it turns. It lowers the open hand around the
    egg and grips it, lifts it back up and pulls it in, then folds it in over the base and sets it down in the
    robot's basket.
    """

    return {
        "drive_to_floor_egg": (
            DriveTo(floor_stance),
            {"done": "face_floor_egg", "door": "door_to_floor_egg", "pull_door": "pull_door_to_floor_egg"},
        ),
        **opening_door("door_to_floor_egg", back_to="drive_to_floor_egg"),
        **pulling_door("pull_door_to_floor_egg", back_to="drive_to_floor_egg"),
        "face_floor_egg": (FaceSide(), {"done": "raise_over_floor_egg"}),
        "raise_over_floor_egg": (down(fixed(FOLD_HEIGHT)), {"done": "straighten_over_floor_egg"}),
        "straighten_over_floor_egg": (SetPose(WRIST_STRAIGHT, WRIST_SECONDS), {"done": "reach_over_floor_egg"}),
        "reach_over_floor_egg": (
            Together(
                SetPose({**WRIST_DOWN, **GRIPPER_OPENED}, WRIST_SECONDS),
                LineUp(egg_position, from_grasp=True),
                MoveArm(reach_from_grasp(egg_position), follow=True),
            ),
            {"done": "lower_to_floor_egg"},
        ),
        "lower_to_floor_egg": (down(height_above(egg_position, -DOWN_GRIP_BELOW)), {"done": "grip_floor_egg"}),
        "grip_floor_egg": (SetPose(GRIPPER_CLOSED_POSE, GRIP_SECONDS), {"done": "check_floor_grip"}),
        "check_floor_grip": (CheckGrip(), {"holding": "lift_floor_egg", "empty": "egg_dropped"}),
        **carrying(
            {
                # Lift the egg back up, pull it in, then rise to driving height while folding it in over the base.
                "lift_floor_egg": (down(fixed(FOLD_HEIGHT)), {"done": "pull_floor_egg_in"}),
                "pull_floor_egg_in": (MoveArm(retracted), {"done": "stow_floor_egg"}),
                "stow_floor_egg": (
                    Together(
                        MoveLift(highest(raised_by(0.0), fixed(DRIVING_HEIGHT))), SetPose(WRIST_STOWED, WRIST_SECONDS)
                    ),
                    {"done": "floor_tilt_held_egg"},
                ),
            }
        ),
        **putting_egg_in_robot_basket(then="choose_egg", prefix="floor_"),
    }


def down(height: NumberFn) -> MoveLift:
    """Move the lift to bring the grasp point, with the hand pointing down, to a height."""

    return MoveLift(height, DOWN_GRASP_ABOVE_LIFT)


def carrying(flow: Flow) -> Flow:
    """Make every state in a part of the flow also listen for the egg dropping out of the hand."""

    return {name: (state, {**next_states, DROPPED: "egg_dropped"}) for name, (state, next_states) in flow.items()}


def make_egg_hunt(eggs: list[EggTarget]) -> StateMachine:
    """Make a state machine that fetches the eggs, nearest first, and collects them in the robot's basket."""

    memory = HuntMemory(
        eggs_left=[egg.egg_id for egg in eggs],
        approaches={egg.egg_id: egg.approach for egg in eggs},
        drawers={egg.egg_id: egg.drawer for egg in eggs if egg.drawer},
        on_floor={egg.egg_id for egg in eggs if egg.on_floor},
    )

    return StateMachine(hunt_flow(), "choose_egg", memory)
