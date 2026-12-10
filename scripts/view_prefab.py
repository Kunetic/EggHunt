"""Opens one prefab in MuJoCo Studio, standing on a floor, and rebuilds it whenever one of its files is saved.

Usage: uv run python scripts/view_prefab.py assets/prefabs/cabinet
Then open http://localhost:8080 in a browser.

Give a prefab's folder, or its .xml or .json file. For a procedural prefab, saving its
builder's Python file rebuilds the scene too.
Slots (where things can be put) are in site group 4, which Studio hides until you turn it on.

Studio shows the scene in a browser by default, because its own window crashes
in MuJoCo 4.1.0 ("Target not found"). Use --gfx opengl_software for a window
drawn without the graphics card.
"""

import argparse
from pathlib import Path

from mujoco.studio import app as studio_app
from mujoco.studio import launch_passive, viewer_protocol

from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.prefabs.prefab_studio_plugin import PrefabScenePlugin


def main() -> None:
    """Start Studio with the prefab plugin and live reloading turned on."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("prefab", type=Path, help="Path to a prefab folder, or its .xml or .json file.")
    parser.add_argument("--gfx", default="web", choices=viewer_protocol.GFX_MODES, help="Studio graphics mode.")
    args = parser.parse_args()

    # A folder is looked up like a prefab library would; a file is used as it is.
    folder = args.prefab.resolve()
    path = PrefabLibrary([folder.parent]).find(folder.name) if folder.is_dir() else folder

    # The browser viewer only accepts connections from this computer.
    config = viewer_protocol.ViewerConfig(title=f"Prefab: {path.stem}", gfx=args.gfx, private=True, hot_reload="model")
    plugins = [studio_app.App(), *studio_app.SIM_PLUGINS, PrefabScenePlugin(path)]
    launch_passive.run(config, plugins=plugins)


if __name__ == "__main__":
    main()
