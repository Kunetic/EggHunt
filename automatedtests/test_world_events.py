"""Tests for the event detector that notices the robot grasping and dropping things."""

from egghunt.world.world_events import DROP_SECONDS, DROPPED, GRASPED, EventDetector
from egghunt.world.world_state import RobotState, WorldState


def world_at(time: float, holding: str | None) -> WorldState:
    robot = RobotState(
        x=0.0, y=0.0, yaw=0.0, lift=0.0, arm=0.0, gripper=0.0, grasp_point=(0.0, 0.0, 0.0), holding=holding
    )
    return WorldState(time=time, robot=robot, objects=[])


def test_picking_something_up_is_one_grasp() -> None:
    detector = EventDetector()

    assert detector.detect(world_at(0.0, None)) == []
    assert detector.detect(world_at(0.1, "egg1")) == [GRASPED]
    assert detector.detect(world_at(0.2, "egg1")) == []


def test_losing_touch_for_a_moment_is_not_a_drop() -> None:
    detector = EventDetector()
    detector.detect(world_at(0.0, "egg1"))

    assert detector.detect(world_at(DROP_SECONDS / 2, None)) == []
    assert detector.detect(world_at(DROP_SECONDS * 0.75, "egg1")) == []
    assert detector.detect(world_at(DROP_SECONDS * 1.5, None)) == []


def test_staying_out_of_the_hand_is_one_drop() -> None:
    detector = EventDetector()
    detector.detect(world_at(0.0, "egg1"))

    assert detector.detect(world_at(0.1, None)) == []
    assert detector.detect(world_at(0.1 + DROP_SECONDS, None)) == [DROPPED]
    assert detector.detect(world_at(1.0, None)) == []


def test_empty_hand_gives_no_events() -> None:
    detector = EventDetector()

    assert [detector.detect(world_at(time, None)) for time in (0.0, 1.0, 2.0)] == [[], [], []]
