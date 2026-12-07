"""Shows the Stretch picking up one egg from a table, in MuJoCo's viewer.

Usage: uv run python scripts/run_egg_grasp.py data/layouts/test_room.json

The egg is placed near the edge of the layout's first table. The robot drives
straight to it, so keep the path from the robot's start to the table clear.
The simulation keeps running after the pick-up until the window is closed.
"""

import argparse
import time
from pathlib import Path

import mujoco
import mujoco.viewer

from egghunt.layout.layout_file import load_layout
from egghunt.robot.control_loop import CONTROL_RATE, run_controller
from egghunt.robot.grasp_controller import GraspController
from egghunt.robot.stretch_model import find_stretch_xml
from egghunt.scene.scene_builder import build_scene
from egghunt.task.table_egg import place_egg_on_table

MAX_SECONDS = 120.0  # Simulated seconds before giving up.


def main() -> None:
    """Build the scene, then run the grasp in the viewer at real-time speed."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("layout", type=Path, help="Path to a layout JSON file with at least one table.")
    args = parser.parse_args()

    # Build the room with the robot, and put an egg on the first table.
    layout = load_layout(args.layout)
    tables = [piece for piece in layout.furniture if piece.type == "table"]
    if not tables:
        raise SystemExit("The layout needs a table to put the egg on.")
    scene = build_scene(layout, mujoco.MjSpec.from_file(str(find_stretch_xml())))
    task = place_egg_on_table(scene, tables[0])

    model = scene.compile()
    data = mujoco.MjData(model)
    controller = GraspController(task.egg_id, task.approach)

    with mujoco.viewer.launch_passive(model, data) as viewer:
        world = run_controller(model, data, controller, {task.egg_id: "egg"}, MAX_SECONDS, real_time(viewer, data))
        outcome = "failed at step" if controller.failed else "finished at step"
        egg = format_point(world.find(task.egg_id).position)
        print(f"Grasp {outcome} '{controller.step}' after {world.time:.1f} s; egg at {egg}")

        keep_running(model, data, viewer)


def real_time(viewer: mujoco.viewer.Handle, data: mujoco.MjData):
    """Return a function that redraws the viewer and waits, so the simulation runs at real-time speed."""

    start = time.perf_counter() - data.time

    def redraw_and_wait() -> None:
        if not viewer.is_running():
            raise SystemExit("Viewer closed.")
        viewer.sync()
        time.sleep(max(0.0, data.time - (time.perf_counter() - start)))

    return redraw_and_wait


def keep_running(model: mujoco.MjModel, data: mujoco.MjData, viewer: mujoco.viewer.Handle) -> None:
    """Keep simulating with the last actuator targets until the viewer is closed."""

    steps_per_tick = max(1, round(1 / (CONTROL_RATE * model.opt.timestep)))
    redraw_and_wait = real_time(viewer, data)

    while viewer.is_running():
        mujoco.mj_step(model, data, nstep=steps_per_tick)
        redraw_and_wait()


def format_point(point: tuple[float, float, float]) -> str:
    """Show a point as (x, y, z) with centimeter precision."""

    return "(" + ", ".join(f"{value:.2f}" for value in point) + ")"


if __name__ == "__main__":
    main()
