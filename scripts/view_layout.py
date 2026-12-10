"""Opens an environment or one of its tasks in MuJoCo Studio and rebuilds the 3D scene whenever a file is saved.

Usage: uv run python scripts/view_layout.py data/environments/test_room/tasks/test_task.json

A task file shows its environment with the robot and the task's objects, like the eggs;
an environment folder (or its environment.json) shows only the apartment.
Then open http://localhost:8080 in a browser.

Studio shows the scene in a browser by default, because its own window crashes
in MuJoCo 4.1.0 ("Target not found"). Use --gfx opengl_software for a window
drawn without the graphics card.
"""

import argparse
from pathlib import Path

from mujoco.studio import app as studio_app
from mujoco.studio import launch_passive, viewer_protocol

from egghunt.task.egghunt_studio import egghunt_scene_plugin


def main() -> None:
    """Start Studio with the layout plugin and live reloading turned on."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path, help="A task file, or an environment folder or its environment.json.")
    parser.add_argument("--gfx", default="web", choices=viewer_protocol.GFX_MODES, help="Studio graphics mode.")
    args = parser.parse_args()

    # The browser viewer only accepts connections from this computer.
    config = viewer_protocol.ViewerConfig(
        title=f"EggHunt: {args.file.name}", gfx=args.gfx, private=True, hot_reload="model"
    )
    plugins = [
        studio_app.App(studio_app.Config(show_toolbar=True)),
        *studio_app.SIM_PLUGINS,
        egghunt_scene_plugin(args.file.resolve()),
    ]
    launch_passive.run(config, plugins=plugins)


if __name__ == "__main__":
    main()
