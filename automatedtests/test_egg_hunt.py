"""Tests for the egg hunt: the Stretch fetches the egg from the table and collects it in its basket.

The full run is the real check that the robot, the egg, its basket and the controller work together.
"""

import json
import math
import shutil
from collections.abc import Callable
from pathlib import Path

import mujoco
import pytest

from egghunt.prefabs.egg import EGG_RADIUS
from egghunt.prefabs.robot_basket import is_inside_robot_basket
from egghunt.robot.control_loop import run_controller
from egghunt.robot.egg_hunt_controller import make_egg_hunt
from egghunt.robot.state_machine import StateMachine
from egghunt.robot.states.check_drawer import DRAWER_PULL_REACH
from egghunt.robot.stretch_model import ROBOT_PREFIX
from egghunt.task.task_scene import TaskScene, load_task_scene
from egghunt.world.sim_reader import read_robot_state, read_world_state

TEST_TASK = Path(__file__).parent / "data" / "test_room" / "tasks" / "test_task.json"
DOOR_TASK = Path(__file__).parent / "data" / "door_rooms" / "tasks" / "door_task.json"
PULL_TASK = Path(__file__).parent / "data" / "door_rooms" / "tasks" / "pull_task.json"
SIDE_PULL_TASK = Path(__file__).parent / "data" / "side_pull_rooms" / "tasks" / "side_pull_task.json"
DRAWER_TASK = Path(__file__).parent / "data" / "drawer_room" / "tasks" / "drawer_task.json"
# The drawer room with a kitchen counter instead of the cabinet: its drawers are deeper than the arm pulls them out,
# and its top drawer's front reaches up to about 0.87 m.
COUNTER_TASK = Path(__file__).parent / "data" / "counter_room" / "tasks" / "counter_task.json"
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
    assert {"pull_drawer", "roll_to_drawer_egg", "push_drawer_shut"} <= states
    assert in_basket_while_shutting == {True}
    assert widest[0] > DRAWER_PULL_REACH
    assert data.joint("cabinet1/drawer_2_slide").qpos[0] < 0.002
    assert max(tilts) < 5
    assert egg_in_robot_basket(model, data)


# The states in which the hand comes down into the drawer, slides in over the egg, rolls to it and lowers around it,
# before it grips it.
INTO_DRAWER = {"lower_into_drawer", "reach_over_drawer_egg", "roll_to_drawer_egg", "lower_to_drawer_egg"}


def drawer_task_with_egg_at(folder: Path, y: float, rotation: float = 0.0, slot: str = "drawer_2") -> Path:
    """Copy the drawer room to a folder, with the egg moved to y in a drawer's slot (more is deeper in), and turned
    by a rotation in degrees: at 0 it lies along the drawer's pull, at 90 across it."""

    room = folder / "drawer_room"
    shutil.copytree(DRAWER_TASK.parents[1], room)
    task_path = room / "tasks" / DRAWER_TASK.name
    task = json.loads(task_path.read_text())
    task["objects"][0]["anchor"]["y"] = y
    task["objects"][0]["anchor"]["rotation"] = rotation
    task["objects"][0]["anchor"]["slot"] = slot
    task_path.write_text(json.dumps(task))
    return task_path


# With the drawer pulled open, an egg at -0.1 lies about 25 cm out of the cabinet, so the hand comes down right above
# it; at 0.02 it lies about 11 cm out, under the drawer above, so the hand comes down in front of it and slides in.
# Turned across the drawer, the egg is longer than the gap between the fingers, which roll to close across its width.
@pytest.mark.parametrize("rotation", [0.0, 90.0], ids=["along", "across"])
@pytest.mark.parametrize("y", [-0.1, 0.02], ids=["far_out", "close_in"])
def test_hand_comes_down_into_a_drawer_without_touching_it(tmp_path: Path, y: float, rotation: float) -> None:
    task_scene = load_or_skip(drawer_task_with_egg_at(tmp_path, y, rotation))
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    states = set()
    openings = []
    egg_spots = []
    touched = set()

    def note() -> None:
        states.add(hunt.current)
        if hunt.current not in INTO_DRAWER:
            return
        openings.append(data.joint("cabinet1/drawer_2_slide").qpos[0])
        egg_spots.append(data.body("egg1").xpos.copy())
        for contact in data.contact[: data.ncon]:
            bodies = {model.body(model.geom_bodyid[geom]).name for geom in (contact.geom1, contact.geom2)}
            if any(name.startswith(ROBOT_PREFIX) for name in bodies) and any(
                name.startswith("cabinet1/") for name in bodies
            ):
                touched.add(tuple(sorted(bodies)))

    run_controller(model, data, hunt, task_scene.tracked(), max_seconds=300, after_tick=note)

    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    assert INTO_DRAWER <= states
    assert not touched
    assert max(openings) - min(openings) < 0.01
    # The fingers don't push the egg before they grip it.
    assert max(math.dist(spot, egg_spots[0]) for spot in egg_spots) < 0.005
    assert egg_in_robot_basket(model, data)


@pytest.mark.parametrize("rotation", [0.0, 90.0])
def test_world_state_shows_which_way_an_egg_lies(tmp_path: Path, rotation: float) -> None:
    task_scene = load_or_skip(drawer_task_with_egg_at(tmp_path, -0.1, rotation))
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    world = read_world_state(model, data, task_scene.tracked())
    long_x, long_y = world.find("egg1").long_axis
    pull_x, pull_y = world.find_drawer("cabinet1/drawer_2").pull

    # Unturned, the egg lies along the drawer's pull; turned a quarter, across it. Either end may come first.
    along = abs(long_x * pull_x + long_y * pull_y)
    assert math.hypot(long_x, long_y) == pytest.approx(1.0)
    assert along == pytest.approx(1.0 if rotation == 0.0 else 0.0, abs=1e-6)


# The states in which the hand comes down over the robot's basket and sets the egg in it.
OVER_BASKET = {
    "drawer_turn_egg_over_robot_basket",
    "drawer_line_up_egg_over_robot_basket",
    "drawer_set_egg_in_robot_basket",
}


def test_robot_steps_aside_from_a_high_open_drawer_to_set_the_egg_down(tmp_path: Path) -> None:
    # The cabinet's top drawer reaches up to about 0.88 m. Open beside the robot, it's in the way of the hand coming
    # down to the basket, unless the robot first rolls along the cabinet.
    task_scene = load_or_skip(drawer_task_with_egg_at(tmp_path, -0.1, slot="drawer_1"))
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    states = set()
    tilts = []
    stepped = []
    touched = set()

    def note() -> None:
        states.add(hunt.current)
        tilts.append(math.degrees(math.acos(min(1.0, data.body("stretch/base_link").xmat[8]))))
        if hunt.current == "step_aside_from_drawer":
            stepped.append(data.body("stretch/base_link").xpos[:2].copy())
        if hunt.current in OVER_BASKET:
            for contact in data.contact[: data.ncon]:
                bodies = {model.body(model.geom_bodyid[geom]).name for geom in (contact.geom1, contact.geom2)}
                if any(name.startswith(ROBOT_PREFIX) for name in bodies) and any(
                    name.startswith("cabinet1/") for name in bodies
                ):
                    touched.add(tuple(sorted(bodies)))

    run_controller(model, data, hunt, task_scene.tracked(), max_seconds=300, after_tick=note)

    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    assert math.dist(stepped[0], stepped[-1]) > 0.1
    assert not touched
    assert max(tilts) < 5
    assert data.joint("cabinet1/drawer_1_slide").qpos[0] < 0.002
    assert egg_in_robot_basket(model, data)


# The states from setting the egg in the basket up to gripping the drawer's handle again to shut it.
BASKET_TO_HANDLE = {
    *OVER_BASKET,
    "shut_turn_hand_to_handle",
    "shut_line_up_with_handle",
    "shut_reach_toward_handle",
    "shut_reach_around_handle",
}


def test_robot_fetches_an_egg_from_a_deep_high_drawer_and_shuts_it() -> None:
    # Pulled partly open, the counter's drawer stays in reach of the hand coming back to its handle; the robot steps
    # aside from it to set the egg in its basket.
    task_scene = load_or_skip(COUNTER_TASK)
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    states = set()
    tilts = []
    touched = set()

    def note() -> None:
        states.add(hunt.current)
        tilts.append(math.degrees(math.acos(min(1.0, data.body("stretch/base_link").xmat[8]))))
        if hunt.current in BASKET_TO_HANDLE:
            for contact in data.contact[: data.ncon]:
                bodies = {model.body(model.geom_bodyid[geom]).name for geom in (contact.geom1, contact.geom2)}
                if any(name.startswith(ROBOT_PREFIX) for name in bodies) and any(
                    name.startswith("counter1/") for name in bodies
                ):
                    touched.add((hunt.current, *sorted(bodies)))

    run_controller(model, data, hunt, task_scene.tracked(), max_seconds=300, after_tick=note)

    assert not hunt.failed, f"Failed in state {hunt.failed_in}"
    assert {"step_aside_from_drawer", "push_drawer_shut"} <= states
    assert not touched
    assert max(tilts) < 5
    assert data.joint("counter1/drawer_1_slide").qpos[0] < 0.002
    assert egg_in_robot_basket(model, data)
