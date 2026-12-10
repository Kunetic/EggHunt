"""Shows the Stretch fetching the eggs of a task and collecting them in its basket, in MuJoCo Studio.

Usage: uv run python scripts/run_egg_hunt.py data/environments/test_room/tasks/test_task.json [--seed N] [--clean]

Volumes in the environment and the task are filled from the files' seeds; --seed uses another seed
instead, for a new scene from the same files.

Studio draws the scene with Filament, for soft shadows and the scene's lights and materials. It shows it
in a browser by default, at the address it prints, because its own window crashes in MuJoCo 4.1.0
("Target not found"). Use --gfx opengl_software for a window drawn without the graphics card.
The camera follows the robot's lift; drag with the mouse to look around it and scroll to zoom.
Studio's camera list (in the toolbar) has a free camera too, which flies with WASD/QE and mouse look;
Ctrl + double-click the robot to follow it again.
The ceiling shows from the start; Studio's geom group toggles hide it (group 4) and the walls (group 1).
--clean hides Studio's panels, toolbar and gizmo, for recording a video; the camera list is then out of reach.
Close the browser tab's viewer or press Ctrl+C to stop. The simulation keeps running after the hunt until then.
"""

import argparse
import time
from collections.abc import Callable
from pathlib import Path

import mujoco
from mujoco.studio import app as studio_app
from mujoco.studio import launch_passive, messages, plugin, ux, viewer_handle, viewer_protocol

from egghunt.prefabs.robot_basket import is_inside_robot_basket
from egghunt.robot.control_loop import CONTROL_RATE, run_controller
from egghunt.robot.egg_hunt_controller import make_egg_hunt
from egghunt.robot.state_machine import StateMachine
from egghunt.robot.stretch_model import ROBOT_PREFIX
from egghunt.task.task_scene import TaskScene, load_task_scene
from egghunt.world.sim_reader import read_robot_state
from scene_toolkit.editor.recording import clean_config
from scene_toolkit.scene.door_latches import find_door_latches, update_latches
from scene_toolkit.scene.scene_builder import CEILING_GROUP
from scene_toolkit.spawning.filling import describe_left_out

MAX_SECONDS = 600.0  # Simulated seconds before giving up.

# The follow camera: what it looks at, how far back, how far down it looks, and from which side,
# in meters and degrees.
CAMERA_TARGET = f"{ROBOT_PREFIX}link_lift"  # The part that slides up and down the mast.
CAMERA_DISTANCE = 1.0
CAMERA_ELEVATION = -40.0
CAMERA_AZIMUTH = 135.0


def main() -> None:
    """Build the task's scene, then run the hunt in Studio at real-time speed."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("task", type=Path, help="Path to a task file, in an environment's tasks/ folder.")
    parser.add_argument("--seed", type=int, help="Seed for filling volumes, instead of the files' seeds.")
    parser.add_argument("--clean", action="store_true", help="Hide Studio's panels, for recording a video.")
    parser.add_argument("--gfx", default="web", choices=viewer_protocol.GFX_MODES, help="Studio graphics mode.")
    args = parser.parse_args()

    task_scene = load_task_scene(args.task, args.seed)
    if task_scene.left_out:
        print(describe_left_out(task_scene.left_out))
    model = task_scene.spec.compile()
    data = mujoco.MjData(model)
    hunt = make_egg_hunt(task_scene.eggs)
    tracked = task_scene.tracked()

    # The browser viewer only accepts connections from this computer.
    config = viewer_protocol.ViewerConfig(title=f"EggHunt: {args.task.name}", gfx=args.gfx, private=True)
    app = studio_app.App(clean_config() if args.clean else studio_app.Config(show_toolbar=True))
    with launch_passive.launch(config, plugins=[app, FollowLift(app)]) as viewer:
        try:
            redraw_and_wait = real_time(viewer, model, data)
            run_controller(model, data, hunt, tracked, MAX_SECONDS, redraw_and_wait)
            report(hunt, data, task_scene)
            keep_running(model, data, viewer, redraw_and_wait)
        except KeyboardInterrupt:
            print("Stopped.")


class FollowLift(plugin.ViewerPlugin):
    """Once the scene has arrived, switch Studio's camera to follow the lift, from the starting distance and angle,
    and show the ceiling, which viewers hide by default.

    MuJoCo's tracking camera aims at the center of mass of a body and everything hanging from it: for the lift,
    that's the lift, the arm and the gripper. Studio's mouse controls keep working on it.
    """

    def __init__(self, app: studio_app.App) -> None:
        self.app = app
        self.aimed = False

    @messages.handler
    def aim(self, _: messages.UpdateEvent) -> None:
        model = getattr(self.viewer, "model", None)
        if self.aimed or model is None:
            return

        camera = self.viewer.camera
        camera.type = mujoco.mjtCamera.mjCAMERA_TRACKING
        camera.trackbodyid = model.body(CAMERA_TARGET).id
        camera.fixedcamid = -1
        camera.distance = CAMERA_DISTANCE
        camera.elevation = CAMERA_ELEVATION
        camera.azimuth = CAMERA_AZIMUTH
        self.app.ux_state.camera_index = ux.TRACKING_CAMERA_IDX
        self.viewer.vis_options.geomgroup[CEILING_GROUP] = 1
        self.aimed = True


def real_time(viewer: viewer_handle.ViewerHandle, model: mujoco.MjModel, data: mujoco.MjData) -> Callable[[], None]:
    """Return a function that sends the state to Studio and waits, so the simulation runs at real-time speed.

    It stops the program when the viewer has been closed.
    """

    start = time.perf_counter() - data.time

    def redraw_and_wait() -> None:
        if not viewer.is_running():
            raise KeyboardInterrupt
        viewer.sync(model, data)
        time.sleep(max(0.0, data.time - (time.perf_counter() - start)))

    return redraw_and_wait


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
    model: mujoco.MjModel,
    data: mujoco.MjData,
    viewer: viewer_handle.ViewerHandle,
    redraw_and_wait: Callable[[], None],
) -> None:
    """Keep simulating with the last actuator targets until the viewer is closed."""

    steps_per_tick = max(1, round(1 / (CONTROL_RATE * model.opt.timestep)))
    latches = find_door_latches(model)

    while viewer.is_running():
        mujoco.mj_step(model, data, nstep=steps_per_tick)
        update_latches(data, latches)
        redraw_and_wait()


if __name__ == "__main__":
    main()
