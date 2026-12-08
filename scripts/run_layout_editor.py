"""Starts the layout editor with a live 3D view of the layout.

Usage: uv run python scripts/run_layout_editor.py data/tasks/test_task.json
Then open http://localhost:8000 in a browser.

Open a task file to edit its layout together with the robot's start spot,
or a layout file to edit only the apartment.
The editor page shows a top view to edit on the left and MuJoCo Studio's 3D view on the right.
Every edit is saved right away, and Studio rebuilds the scene from the saved files.
"""

import argparse
import threading
from pathlib import Path

from mujoco.studio import app as studio_app
from mujoco.studio import launch_passive, viewer_protocol

from egghunt.task.egghunt_studio import egghunt_scene_plugin
from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.editor.editor_server import EditorServer
from scene_toolkit.editor.editor_session import EditorSession
from scene_toolkit.editor.port_check import require_free_ports

WEB_ROOT = Path(__file__).resolve().parent.parent / "web"


def main() -> None:
    """Start the editor server in the background and Studio in front."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path, help="Path to a task or layout JSON file.")
    parser.add_argument("--port", type=int, default=8000, help="Port for the editor page.")
    parser.add_argument("--studio-port", type=int, default=8080, help="Port for Studio's 3D view.")
    args = parser.parse_args()
    path = args.file.resolve()
    require_free_ports([args.port, args.studio_port])

    # The editor server answers the editor page from a background thread.
    studio_url = f"http://localhost:{args.studio_port}/"
    server = EditorServer(args.port, EditorSession(path), egghunt_catalog(), WEB_ROOT, studio_url)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Layout editor running at http://localhost:{args.port}/")

    # Studio shows the scene in 3D and rebuilds it whenever the editor saves.
    config = viewer_protocol.ViewerConfig(
        title=f"EggHunt: {path.name}", gfx="web", http_port=args.studio_port, private=True, hot_reload="model"
    )
    plugins = [studio_app.App(), *studio_app.SIM_PLUGINS, egghunt_scene_plugin(path)]
    launch_passive.run(config, plugins=plugins)


if __name__ == "__main__":
    main()
