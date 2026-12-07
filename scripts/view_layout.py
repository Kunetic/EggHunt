"""Opens a layout or task file in MuJoCo Studio and rebuilds the 3D scene whenever a file is saved.

Usage: uv run python scripts/view_layout.py data/tasks/test_task.json

A task file shows its apartment with the robot, the basket and the eggs;
a layout file shows only the apartment.
Then open http://localhost:8080 in a browser.

Studio shows the scene in a browser by default, because its own window crashes
in MuJoCo 4.1.0 ("Target not found"). Use --gfx opengl_software for a window
drawn without the graphics card.
"""

import argparse
from pathlib import Path

from mujoco.studio import app as studio_app
from mujoco.studio import launch_passive, viewer_protocol

from egghunt.scene.layout_studio_plugin import LayoutScenePlugin


def main() -> None:
    """Start Studio with the layout plugin and live reloading turned on."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path, help="Path to a task or layout JSON file.")
    parser.add_argument("--gfx", default="web", choices=viewer_protocol.GFX_MODES, help="Studio graphics mode.")
    args = parser.parse_args()

    # The browser viewer only accepts connections from this computer.
    config = viewer_protocol.ViewerConfig(
        title=f"EggHunt: {args.file.name}", gfx=args.gfx, private=True, hot_reload="model"
    )
    plugins = [studio_app.App(), *studio_app.SIM_PLUGINS, LayoutScenePlugin(args.file.resolve())]
    launch_passive.run(config, plugins=plugins)


if __name__ == "__main__":
    main()
