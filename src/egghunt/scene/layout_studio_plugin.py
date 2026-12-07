"""Shows a layout file as a live 3D scene in MuJoCo Studio.

This is a Studio plugin. When Studio asks for a model, it builds one from the layout file
and the Stretch robot. It asks Studio to watch both files, so saving the layout
(by hand or from the layout editor) rebuilds the 3D scene.
"""

from pathlib import Path

import mujoco
from mujoco.studio import messages, plugin

from egghunt.layout.layout_file import load_layout
from egghunt.robot.stretch_model import find_stretch_xml
from egghunt.scene.scene_builder import build_scene


class LayoutScenePlugin(plugin.SimPlugin):
    """Builds the Studio scene from a layout file and rebuilds it when the file changes."""

    def __init__(self, layout_path: Path) -> None:
        self.layout_path = layout_path

    @messages.handler
    def on_load_model(self, event: messages.LoadModelEvent) -> bool:
        """Build the scene and hand it to Studio."""

        # A file dropped onto the viewer is loaded by Studio itself.
        if event.path:
            return False

        robot_xml = find_stretch_xml()
        watched_files = [self.layout_path, robot_xml]

        # A broken layout shows an empty scene instead of crashing,
        # and the files stay watched so saving a fix brings the scene back.
        try:
            layout = load_layout(self.layout_path)
            scene = build_scene(layout, mujoco.MjSpec.from_file(str(robot_xml)))
            model = scene.compile()
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Could not build scene from {self.layout_path}: {error}")
            model = mujoco.MjSpec().compile()

        self.handle.set_model(model, watch=watched_files)

        return True
