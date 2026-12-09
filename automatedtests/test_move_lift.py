"""Tests for moving the lift: a goal past the lift's top or bottom stops there, so the move still ends."""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.move_lift import MoveLift
from egghunt.robot.states.targets import fixed
from egghunt.robot.stretch_geometry import GRASP_ABOVE_LIFT, LIFT_MAX
from egghunt.world.world_state import RobotState, WorldState


def world_with_lift(lift: float, time: float) -> WorldState:
    robot = RobotState(x=0.0, y=0.0, yaw=0.0, lift=lift, arm=0.0, gripper=0.0, grasp_point=(0.0, 0.0, 0.0))
    return WorldState(time=time, robot=robot, objects=[])


def run_to(height: float, start_lift: float) -> tuple[str | None, float]:
    """Move the lift toward a grasp height, with the lift following its target at once; return the outcome after
    a while, and the highest or lowest target set."""

    memory = HuntMemory(eggs_left=[], approaches={})
    memory.targets["lift"] = start_lift
    state = MoveLift(fixed(height))
    state.enter(memory, world_with_lift(start_lift, 0.0))
    outcome, targets = None, []
    for tick in range(1, 400):
        outcome = state.update(memory, world_with_lift(memory.targets["lift"], tick * 0.05))
        targets.append(memory.targets["lift"])
        if outcome:
            break

    return outcome, max(targets) if height > 0 else min(targets)


def test_a_raise_past_the_lift_top_ends_at_the_top() -> None:
    # Like rising 10 cm after dropping an egg with the lift near its top, at a tall counter.
    outcome, highest = run_to(LIFT_MAX + GRASP_ABOVE_LIFT + 0.05, start_lift=LIFT_MAX - 0.05)

    assert outcome == "done"
    assert highest == LIFT_MAX


def test_a_lowering_past_the_bottom_ends_at_the_bottom() -> None:
    outcome, lowest = run_to(-1.0, start_lift=0.05)

    assert outcome == "done"
    assert lowest == 0.0
