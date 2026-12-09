"""Tests for the egg hunt: the Stretch fetches the egg from the table and collects it in its basket.

The full run is the real check that the robot, the egg, its basket and the controller work together.
"""

import math
from collections.abc import Callable
from pathlib import Path

import mujoco
import pytest

from egghunt.prefabs.egg import EGG_RADIUS
from egghunt.prefabs.robot_basket import is_inside_robot_basket
from egghunt.robot.control_loop import run_controller
from egghunt.robot.egg_hunt_controller import make_egg_hunt
from egghunt.robot.state_machine import StateMachine
from egghunt.task.task_scene import TaskScene, load_task_scene
from egghunt.world.sim_reader import read_robot_state, read_world_state

TEST_TASK = Path(__file__).parent / "data" / "test_room" / "tasks" / "test_task.json"
DOOR_TASK = Path(__file__).parent / "data" / "door_rooms" / "tasks" / "door_task.json"
PULL_TASK = Path(__file__).parent / "data" / "door_rooms" / "tasks" / "pull_task.json"
SIDE_PULL_TASK = Path(__file__).parent / "data" / "side_pull_rooms" / "tasks" / "side_pull_task.json"
DRAWER_TASK = Path(__file__).parent / "data" / "drawer_room" / "tasks" / "drawer_task.json"
FLOOR_TASK = Path(__file__).parent / "data" / "drawer_room" / "tasks" / "floor_task.json"
TABLE_HEIGHT = 0.75  # The test room's table.


@pytest.fixture
def task_scene() -> TaskScene:
    """Build the test task, or skip when Menagerie isn't installed."""

    try:
        return load_task_scene(TEST_TASK)
    except FileNotFoundError as error:
        pytest.skip(str(error))


def test_egg_is_placed_near_the_table_edge(task_scene: TaskScene) -> None:
    # The test table stands at (2, 3.5), 0.8 m deep and not turned, so its near edge is at y = 3.1.
    egg = task_scene.eggs[0]

    assert egg.position[:2] == pytest.approx((2.0, 3.2))
    assert egg.approach == pytest.approx((0.0, 1.0))


def test_egg_settles_on_the_table(task_scene: TaskScene) -> None:
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_step(model, data, nstep=500)

    assert data.body("egg1").xpos[2] == pytest.approx(TABLE_HEIGHT + EGG_RADIUS, abs=0.005)


def test_world_state_shows_robot_start_and_egg(task_scene: TaskScene) -> None:
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    world = read_world_state(model, data, task_scene.tracked())
    # The test task's robot starts at (1.5, 1.5), facing along +y.
    assert (world.robot.x, world.robot.y) == pytest.approx((1.5, 1.5))
    assert world.robot.yaw == pytest.approx(math.pi / 2)
    assert world.find("egg1").position == pytest.approx(task_scene.eggs[0].position)


def egg_in_robot_basket(model: mujoco.MjModel, data: mujoco.MjData) -> bool:
    """Let the egg come to rest, then tell whether it lies in the robot's basket."""

    mujoco.mj_step(model, data, nstep=500)
    robot = read_robot_state(data, holding=None)

    return is_inside_robot_basket(tuple(data.body("egg1").xpos), robot.basket_floor, robot.yaw)


def test_robot_puts_the_egg_in_its_basket(task_scene: TaskScene) -> None:
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)

    world = run_controller(model, data, hunt, task_scene.tracked(), max_seconds=200)
    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    assert hunt.finished

    assert world.robot.holding is None
    assert egg_in_robot_basket(model, data)


def move_egg_once(hunt: StateMachine, data: mujoco.MjData, state: str, position: tuple) -> Callable[[], None]:
    """Return a tick function that takes the egg out of the hand and puts it at a position.

    It does so once, the first time the hunt is in the given state.
    """

    moved = False

    def move() -> None:
        nonlocal moved
        if not moved and hunt.current == state:
            joint = data.joint("egg1/joint")
            joint.qpos[:3] = position
            joint.qvel[:] = 0.0
            moved = True

    return move


def test_egg_dropped_on_the_floor_is_given_up(task_scene: TaskScene) -> None:
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    drop = move_egg_once(hunt, data, "stow_with_egg", (0.8, 0.8, EGG_RADIUS))

    run_controller(model, data, hunt, task_scene.tracked(), max_seconds=200, after_tick=drop)
    assert hunt.failed and hunt.failed_in == "choose_egg"
    assert hunt.memory.gave_up


def test_egg_dropped_back_on_the_table_is_fetched_again(task_scene: TaskScene) -> None:
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    drop = move_egg_once(hunt, data, "stow_with_egg", task_scene.eggs[0].position)

    run_controller(model, data, hunt, task_scene.tracked(), max_seconds=300, after_tick=drop)
    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    assert egg_in_robot_basket(model, data)


def test_robot_opens_the_door_on_its_way() -> None:
    # The egg is in the upper room; the robot starts in the lower one, behind a latched door.
    try:
        task_scene = load_task_scene(DOOR_TASK)
    except FileNotFoundError as error:
        pytest.skip(str(error))
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    states = set()
    tilts = []

    def note() -> None:
        states.add(hunt.current)
        # How far the base leans from upright: pressing the lever must not pry the robot over.
        tilts.append(math.degrees(math.acos(min(1.0, data.body("stretch/base_link").xmat[8]))))

    run_controller(model, data, hunt, task_scene.tracked(), max_seconds=300, after_tick=note)

    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    assert {"door_to_egg_press_lever", "door_to_egg_roll_door_open", "door_to_egg_stow_after_door"} <= states
    assert max(tilts) < 5
    assert math.degrees(data.joint("door1/hinge").qpos[0]) > 60
    assert egg_in_robot_basket(model, data)


def test_robot_pulls_the_door_open_on_its_way() -> None:
    # The egg lies on the lower room's floor; the robot starts in the upper one, behind the latched door that opens
    # toward it, hinged on its left as it faces the door.
    task_scene = load_or_skip(PULL_TASK)
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    states = set()
    tilts = []

    def note() -> None:
        states.add(hunt.current)
        tilts.append(math.degrees(math.acos(min(1.0, data.body("stretch/base_link").xmat[8]))))

    run_controller(model, data, hunt, task_scene.tracked(), max_seconds=400, after_tick=note)

    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    pulled = {"pull_by_lever", "hook_edge", "pull_by_edge", "swing_round", "push_wide_open", "back_through"}
    assert {f"pull_door_to_floor_egg_{part}" for part in pulled} <= states
    assert max(tilts) < 2
    assert math.degrees(data.joint("door1/hinge").qpos[0]) > 85
    assert egg_in_robot_basket(model, data)


def test_robot_pulls_a_door_hinged_on_its_right_open_on_its_way() -> None:
    # As above, but the door is hinged on the robot's right as it faces the door, and its doorway lies away from the
    # corner: the robot pulls it standing sideways to it, beyond its free edge.
    task_scene = load_or_skip(SIDE_PULL_TASK)
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    states = set()
    tilts = []

    def note() -> None:
        states.add(hunt.current)
        tilts.append(math.degrees(math.acos(min(1.0, data.body("stretch/base_link").xmat[8]))))

    run_controller(model, data, hunt, task_scene.tracked(), max_seconds=500, after_tick=note)

    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    pulled = {"pull_by_lever", "hook_edge", "pull_by_edge", "sweep_open", "push_wide_open", "leave_through"}
    assert {f"pull_door_to_floor_egg_right_{part}" for part in pulled} <= states
    assert max(tilts) < 2
    assert math.degrees(data.joint("door1/hinge").qpos[0]) > 80
    assert egg_in_robot_basket(model, data)


def load_or_skip(path: Path) -> TaskScene:
    """Build a task, or skip when Menagerie isn't installed."""

    try:
        return load_task_scene(path)
    except FileNotFoundError as error:
        pytest.skip(str(error))


def test_world_state_shows_the_drawers() -> None:
    task_scene = load_or_skip(DRAWER_TASK)
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    data.joint("cabinet1/drawer_2_slide").qpos[0] = 0.2
    mujoco.mj_forward(model, data)

    world = read_world_state(model, data, task_scene.tracked())
    drawer = world.find_drawer("cabinet1/drawer_2")

    # The cabinet stands against the room's top wall, at x = 2, so its drawers slide out along -y.
    assert len(world.drawers) == 3
    assert drawer.pull == pytest.approx((0.0, -1.0), abs=1e-9)
    assert drawer.opening == pytest.approx(0.2)
    assert drawer.handle[0] == pytest.approx(2.0)
    assert drawer.shut(drawer.handle)[1] == pytest.approx(drawer.handle[1] + 0.2)
    # The cabinet's face is where the drawer's front is when shut; a point 0.1 m in front of it is out by 0.1 m.
    face_y = drawer.front[1] + 0.2
    assert drawer.out_of_furniture(2.0, face_y - 0.1) == pytest.approx(0.1)


def test_robot_picks_an_egg_up_from_the_floor_into_its_basket() -> None:
    # The egg lies on the drawer room's floor, off to the robot's right.
    task_scene = load_or_skip(FLOOR_TASK)
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    states = set()
    tilts = []

    def note() -> None:
        states.add(hunt.current)
        tilts.append(math.degrees(math.acos(min(1.0, data.body("stretch/base_link").xmat[8]))))

    assert task_scene.eggs[0].on_floor
    assert task_scene.eggs[0].position == pytest.approx((3.0, 1.2, EGG_RADIUS))

    run_controller(model, data, hunt, task_scene.tracked(), max_seconds=200, after_tick=note)

    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    assert {"reach_over_floor_egg", "lower_to_floor_egg", "floor_set_egg_in_robot_basket"} <= states
    assert max(tilts) < 5
    assert egg_in_robot_basket(model, data)


def test_robot_fetches_an_egg_from_a_drawer_and_shuts_it_with_the_egg_in_its_basket() -> None:
    # The egg lies in the cabinet's middle drawer, against the room's far wall.
    task_scene = load_or_skip(DRAWER_TASK)
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    states = set()
    tilts = []
    widest = [0.0]
    in_basket_while_shutting = set()

    def note() -> None:
        states.add(hunt.current)
        if hunt.current == "push_drawer_shut":
            robot = read_robot_state(data, holding=None)
            egg = tuple(data.body("egg1").xpos)
            in_basket_while_shutting.add(is_inside_robot_basket(egg, robot.basket_floor, robot.yaw))
        tilts.append(math.degrees(math.acos(min(1.0, data.body("stretch/base_link").xmat[8]))))
        widest[0] = max(widest[0], data.joint("cabinet1/drawer_2_slide").qpos[0])

    run_controller(model, data, hunt, task_scene.tracked(), max_seconds=300, after_tick=note)

    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    assert {"pull_drawer", "reach_around_drawer_egg", "push_drawer_shut"} <= states
    assert in_basket_while_shutting == {True}
    assert widest[0] > 0.35
    assert data.joint("cabinet1/drawer_2_slide").qpos[0] < 0.002
    assert max(tilts) < 5
    assert egg_in_robot_basket(model, data)
