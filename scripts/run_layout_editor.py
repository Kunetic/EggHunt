"""Starts the layout editor with a live 3D view of the environment being edited.

Usage: uv run python scripts/run_layout_editor.py data/environments/test_room
Then open http://localhost:8000 in a browser.

Give an environment folder, its environment.json, or one of its task files to start on that task;
without one, it starts a new environment. The Layer button picks the environment or one of its tasks
to edit; its menus also open, make and save environments, make tasks, and run the shown task's egg hunt
in MuJoCo's viewer.
The editor page shows a top view to edit on the left and MuJoCo Studio's 3D view on the right.
Edits go to a preview in data/generated/editor/ that Studio shows live; the real files change on Save.
"""

import argparse
import threading
from pathlib import Path

from mujoco.studio import app as studio_app
from mujoco.studio import launch_passive, viewer_protocol

from egghunt.task.egghunt_studio import EDITOR_FOLDERS, RUN_FOLDER, egghunt_scene_plugin, hunt_command
from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.editor.editor_files import PREVIEW_TASK
from scene_toolkit.editor.editor_server import EditorServer
from scene_toolkit.editor.editor_session import EditorSession
from scene_toolkit.editor.port_check import require_free_ports
from scene_toolkit.editor.task_runner import TaskRunner
from scene_toolkit.environment.environment_folder import task_file

WEB_ROOT = Path(__file__).resolve().parent.parent / "web"


def main() -> None:
    """Start the editor server in the background and Studio in front."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "file", type=Path, nargs="?", help="An environment folder or one of its files; leave out for a new environment."
    )
    parser.add_argument("--port", type=int, default=8000, help="Port for the editor page.")
    parser.add_argument("--studio-port", type=int, default=8080, help="Port for Studio's 3D view.")
    args = parser.parse_args()
    path = args.file.resolve() if args.file else None
    require_free_ports([args.port, args.studio_port])

    # The editor server answers the editor page from a background thread.
    studio_url = f"http://localhost:{args.studio_port}/"
    session = EditorSession(EDITOR_FOLDERS, path)
    runner = TaskRunner(hunt_command, RUN_FOLDER)
    server = EditorServer(args.port, session, egghunt_catalog(), WEB_ROOT, studio_url, runner)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Layout editor running at http://localhost:{args.port}/")

    # Studio shows the editor's preview in 3D and rebuilds it after every edit.
    config = viewer_protocol.ViewerConfig(
        title="EggHunt layout editor", gfx="web", http_port=args.studio_port, private=True, hot_reload="model"
    )
    plugins = [
        studio_app.App(),
        *studio_app.SIM_PLUGINS,
        egghunt_scene_plugin(task_file(EDITOR_FOLDERS.preview, PREVIEW_TASK)),
    ]
    try:
        launch_passive.run(config, plugins=plugins)
    finally:
        runner.stop()  # Don't leave a hunt's window open after the editor is gone.


if __name__ == "__main__":
    main()
