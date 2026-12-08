"""Shows the Stretch fetching the eggs of a task and collecting them in its basket, in MuJoCo's viewer.

Usage: uv run python scripts/run_egg_hunt.py data/environments/test_room/tasks/test_task.json [--seed N]

Volumes in the environment and the task are filled from the files' seeds; --seed uses another seed
instead, for a new scene from the same files.

The camera follows the robot's lift; drag with the mouse to look around it, scroll to zoom,
and drag with the right mouse button to shift the view (it keeps following from there).
Press 1 to hide or show the walls. Close the window or press Ctrl+C to stop.
The simulation keeps running after the hunt until then.
"""

import argparse
import threading
import time
from collections.abc import Callable
from pathlib import Path

import mujoco
import mujoco.viewer
import numpy as np

from egghunt.prefabs.robot_basket import is_inside_robot_basket
from egghunt.robot.control_loop import CONTROL_RATE, run_controller
from egghunt.robot.egg_hunt_controller import make_egg_hunt
from egghunt.robot.state_machine import StateMachine
from egghunt.robot.stretch_model import ROBOT_PREFIX
from egghunt.task.task_scene import TaskScene, load_task_scene
from egghunt.world.sim_reader import read_robot_state
from scene_toolkit.scene.door_latches import find_door_latches, update_latches
from scene_toolkit.spawning.filling import describe_left_out

MAX_SECONDS = 600.0  # Simulated seconds before giving up.
VIEWER_CLOSE_SECONDS = 5.0  # Longest wait for the viewer's window to shut down.

# The follow camera: what it looks at, how far back, how far down it looks, and from which side,
# in meters and degrees.
CAMERA_TARGET = f"{ROBOT_PREFIX}link_lift"  # The part that slides up and down the mast.
CAMERA_DISTANCE = 1.0
CAMERA_ELEVATION = -40.0
CAMERA_AZIMUTH = 135.0


def main() -> None:
    """Build the task's scene, then run the hunt in the viewer at real-time speed."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("task", type=Path, help="Path to a task file, in an environment's tasks/ folder.")
    parser.add_argument("--seed", type=int, help="Seed for filling volumes, instead of the files' seeds.")
    args = parser.parse_args()

    task_scene = load_task_scene(args.task, args.seed)
    if task_scene.left_out:
        print(describe_left_out(task_scene.left_out))
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    tracked = task_scene.tracked()

    threads_before = set(threading.enumerate())
    viewer = mujoco.viewer.launch_passive(model, data)
    try:
        set_up_camera(viewer)
        redraw_and_wait = real_time(viewer, data)
        run_controller(model, data, hunt, tracked, MAX_SECONDS, redraw_and_wait)
        report(hunt, data, task_scene)
        keep_running(model, data, viewer, redraw_and_wait)
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        close_viewer(viewer, set(threading.enumerate()) - threads_before)


def set_up_camera(viewer: mujoco.viewer.Handle) -> None:
    """Point the viewer's camera at the robot from the starting distance and angle.

    It is a free camera that real_time keeps aiming at the lift. MuJoCo's own tracking
    camera can only look at a robot's center of mass, which sits low in the base.
    """

    with viewer.lock():
        viewer.cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        viewer.cam.distance = CAMERA_DISTANCE
        viewer.cam.elevation = CAMERA_ELEVATION
        viewer.cam.azimuth = CAMERA_AZIMUTH


def real_time(viewer: mujoco.viewer.Handle, data: mujoco.MjData) -> Callable[[], None]:
    """Return a function that redraws the viewer and waits, so the simulation runs at real-time speed.

    It also keeps the camera aimed at the robot's lift, and stops the program when the
    viewer window has been closed.
    """

    start = time.perf_counter() - data.time
    follow = follow_lift(viewer, data)

    def redraw_and_wait() -> None:
        if not viewer.is_running():
            raise KeyboardInterrupt
        follow()
        viewer.sync()
        time.sleep(max(0.0, data.time - (time.perf_counter() - start)))

    return redraw_and_wait


def follow_lift(viewer: mujoco.viewer.Handle, data: mujoco.MjData) -> Callable[[], None]:
    """Return a function that aims the camera at the lift, plus however far the user has shifted the view.

    Dragging with the right mouse button moves the camera's aim point. Each call adds that
    move to the offset, so the shift stays instead of snapping back to the lift.
    """

    offset = np.zeros(3)
    aimed_at = None

    def aim() -> None:
        nonlocal aimed_at
        with viewer.lock():
            if aimed_at is not None:
                offset[:] += viewer.cam.lookat - aimed_at
            aimed_at = data.body(CAMERA_TARGET).xpos + offset
            viewer.cam.lookat[:] = aimed_at

    return aim


def report(hunt: StateMachine, data: mujoco.MjData, task_scene: TaskScene) -> None:
    """Print how the hunt went and how many eggs ended up in the robot's basket."""

    robot = read_robot_state(data, holding=None)
    in_basket = sum(
        is_inside_robot_basket(tuple(data.body(egg.egg_id).xpos), robot.basket_floor, robot.yaw)
        for egg in task_scene.eggs
    )
    outcome = f"failed in state '{hunt.failed_in}'" if hunt.failed else "finished"
    print(f"Hunt {outcome} after {data.time:.1f} s; {in_basket} of {len(task_scene.eggs)} eggs in the basket.")


def keep_running(
    model: mujoco.MjModel, data: mujoco.MjData, viewer: mujoco.viewer.Handle, redraw_and_wait: Callable[[], None]
) -> None:
    """Keep simulating with the last actuator targets until the viewer is closed."""

    steps_per_tick = max(1, round(1 / (CONTROL_RATE * model.opt.timestep)))
    latches = find_door_latches(model)

    while viewer.is_running():
        mujoco.mj_step(model, data, nstep=steps_per_tick)
        update_latches(data, latches)
        redraw_and_wait()


def close_viewer(viewer: mujoco.viewer.Handle, viewer_threads: set[threading.Thread]) -> None:
    """Close the viewer's window and wait until it is gone.

    Closing only asks the viewer's own thread to stop. If Python exits while that thread
    is still drawing, the program crashes, so wait for the thread to finish first.
    """

    viewer.close()
    for thread in viewer_threads:
        thread.join(VIEWER_CLOSE_SECONDS)


if __name__ == "__main__":
    main()
