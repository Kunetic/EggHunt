"""Tests for the hunt's checks on whether the egg is in the hand, and what to do when it isn't."""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.check_dropped_egg import MAX_ATTEMPTS, CheckDroppedEgg
from egghunt.robot.states.check_grip import CheckGrip
from egghunt.world.world_state import ObjectState, RobotState, WorldState

TABLE_TOP_EGG = (1.0, 1.0, 0.78)
FLOOR_EGG = (1.0, 1.0, 0.025)


def world_with_egg(position: tuple[float, float, float], holding: str | None = None) -> WorldState:
    robot = RobotState(
        x=0.0, y=0.0, yaw=0.0, lift=0.0, arm=0.0, gripper=0.0, grasp_point=(0.0, 0.0, 0.0), holding=holding
    )
    return WorldState(time=0.0, robot=robot, objects=[ObjectState("egg1", "egg", position)])


def fetching_egg1() -> HuntMemory:
    return HuntMemory(eggs_left=[], approaches={"egg1": (0.0, 1.0)}, egg_id="egg1")


def test_grip_check_tells_holding_from_empty() -> None:
    memory = fetching_egg1()

    assert CheckGrip().update(memory, world_with_egg(TABLE_TOP_EGG, holding="egg1")) == "holding"
    assert CheckGrip().update(memory, world_with_egg(TABLE_TOP_EGG)) == "empty"


def test_egg_on_a_table_is_tried_again_from_its_own_side() -> None:
    memory = fetching_egg1()
    memory.approach = (1.0, 0.0)  # As if the robot had turned toward a door.

    assert CheckDroppedEgg().update(memory, world_with_egg(TABLE_TOP_EGG)) == "on_surface"
    assert memory.approach == (0.0, 1.0)


def test_egg_on_the_floor_is_lost() -> None:
    assert CheckDroppedEgg().update(fetching_egg1(), world_with_egg(FLOOR_EGG)) == "lost"


def test_egg_that_lay_on_the_floor_to_begin_with_is_tried_again() -> None:
    memory = fetching_egg1()
    memory.on_floor.add("egg1")

    assert CheckDroppedEgg().update(memory, world_with_egg(FLOOR_EGG)) == "on_surface"


def test_egg_is_given_up_after_too_many_tries() -> None:
    memory = fetching_egg1()
    outcomes = [CheckDroppedEgg().update(memory, world_with_egg(TABLE_TOP_EGG)) for _ in range(MAX_ATTEMPTS)]

    assert outcomes == ["on_surface"] * (MAX_ATTEMPTS - 1) + ["lost"]


def test_egg_that_fell_into_the_robot_basket_counts_as_fetched() -> None:
    # The robot stands at the origin with its basket's floor there too.
    assert CheckDroppedEgg().update(fetching_egg1(), world_with_egg((0.0, 0.0, 0.03))) == "in_robot_basket"
