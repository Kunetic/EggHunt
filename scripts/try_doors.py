"""Opens an environment in MuJoCo's viewer with the physics running, to try its doors by hand.

Usage: uv run python scripts/try_doors.py data/environments/test_room

Doors with a leaf swing on their hinge and have a lever handle on both faces. A latched door only
opens after its lever is pressed down far enough; shut it again with the lever up, and it latches.
To push or pull something, double-click it to select it, then hold Ctrl and drag with the right mouse
button (or the left one, to turn it). Press 1 to hide or show the walls. Close the window or press Ctrl+C to stop.
"""

import argparse
import threading
import time
from pathlib import Path

import mujoco
import mujoco.viewer

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.environment.environment_folder import environment_file
from scene_toolkit.layout.layout_file import load_layout
from scene_toolkit.scene.door_latches import find_door_latches, is_latched, update_latches
from scene_toolkit.scene.scene_builder import build_scene
from scene_toolkit.spawning.filling import fill_volumes

TICK = 0.01  # Seconds of simulation between redraws and latch updates.
VIEWER_CLOSE_SECONDS = 5.0  # Longest wait for the viewer's window to shut down.


def main() -> None:
    """Build the environment's scene, then simulate it in real time until the viewer is closed."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("environment", type=Path, help="An environment folder.")
    args = parser.parse_args()

    catalog = egghunt_catalog()
    filled = fill_volumes(load_layout(environment_file(args.environment)), None, catalog)
    model = build_scene(filled.layout, catalog).spec.compile()
    data = mujoco.MjData(model)
    latches = find_door_latches(model)
    if not latches:
        print("This environment has no door with a leaf; give a door one in the layout editor.")

    steps = max(1, round(TICK / model.opt.timestep))
    threads_before = set(threading.enumerate())
    viewer = mujoco.viewer.launch_passive(model, data)
    try:
        start = time.perf_counter()
        shown = {}
        while viewer.is_running():
            mujoco.mj_step(model, data, nstep=steps)
            update_latches(data, latches)
            viewer.sync()

            # Tell when a door latches or unlatches.
            for latch in latches:
                if shown.get(latch.name) != (latched := is_latched(data, latch)):
                    shown[latch.name] = latched
                    print(f"Door {latch.name} {'latched' if latched else 'unlatched'}")
            time.sleep(max(0.0, data.time - (time.perf_counter() - start)))
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        # Python crashes if it exits while the viewer's thread is still drawing.
        viewer.close()
        for thread in set(threading.enumerate()) - threads_before:
            thread.join(VIEWER_CLOSE_SECONDS)


if __name__ == "__main__":
    main()
