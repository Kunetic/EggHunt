"""Shows one prefab on its own, standing on a floor, as a live 3D scene in MuJoCo Studio.

This is a Studio plugin. When Studio asks for a model, it builds a small scene:
a floor, a light and the prefab at the middle. It asks Studio to watch every file
in the prefab's folder, and for a procedural prefab also its builder's Python file.
Saving any of them rebuilds the scene, so a prefab can be worked on while watching it.
Builder code is reloaded before every rebuild, so changes to it show up too.

It's meant to grow into a prefab editor: an editor page can change the prefab's files,
and this plugin shows the result.
"""

import importlib
import importlib.util
from pathlib import Path

import mujoco
from mujoco.studio import messages, plugin

from scene_toolkit.prefabs.prefab_loader import load_prefab, place_prefab
from scene_toolkit.prefabs.procedural_prefab import load_procedural_prefab

FLOOR_HALF_SIZE = 3.0  # Meters from the middle to the floor's edge.
FLOOR_COLOR = [0.5, 0.5, 0.5, 1.0]
MAIN_LIGHT_DIRECTION = [0.4, 0.6, -0.8]  # Shining from the front-left (prefabs face -y), down at a slant.


class PrefabScenePlugin(plugin.SimPlugin):
    """Builds the Studio scene from a prefab file and rebuilds it when one of its files changes."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @messages.handler
    def on_load_model(self, event: messages.LoadModelEvent) -> bool:
        """Build the scene and hand it to Studio."""

        # A file dropped onto the viewer is loaded by Studio itself.
        if event.path:
            return False

        # A broken prefab shows an empty scene instead of crashing,
        # and the files stay watched so saving a fix brings the scene back.
        watched_files = [self.path]
        try:
            watched_files = prefab_source_files(self.path)
            reload_builder(self.path)
            model = build_prefab_scene(self.path).compile()
        except Exception as error:  # Builder code can fail in any way while it's being written.
            print(f"Could not build prefab {self.path}: {error}")
            model = mujoco.MjSpec().compile()

        self.handle.set_model(model, watch=watched_files)

        return True


def build_prefab_scene(path: Path) -> mujoco.MjSpec:
    """Build a scene with a floor, a light, and the prefab standing in the middle."""

    scene = mujoco.MjSpec()
    scene.modelname = path.stem

    floor_size = [FLOOR_HALF_SIZE, FLOOR_HALF_SIZE, 0.1]
    scene.worldbody.add_geom(name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=floor_size, rgba=FLOOR_COLOR)
    # A soft light from straight above, and a main light from the front-left, high up.
    # Only the main light casts shadows, so they fall to the side and read as shadows.
    directional = mujoco.mjtLightType.mjLIGHT_DIRECTIONAL
    scene.worldbody.add_light(pos=[0, 0, 4], dir=[0, 0, -1], type=directional, diffuse=[0.4] * 3, castshadow=False)
    scene.worldbody.add_light(pos=[-2, -3, 4], dir=MAIN_LIGHT_DIRECTION, type=directional, diffuse=[0.6] * 3)
    place_prefab(scene, load_prefab(path), path.stem, (0.0, 0.0, 0.0), 0.0)

    return scene


def prefab_source_files(path: Path) -> list[Path]:
    """Return every file the prefab is made from: its folder's files, and its builder's code if it has one."""

    files = sorted(file for file in path.parent.rglob("*") if file.is_file())
    if path.suffix == ".json":
        module_spec = importlib.util.find_spec(builder_module_name(path))
        files.append(Path(module_spec.origin))

    return files


def reload_builder(path: Path) -> None:
    """Load the newest version of a procedural prefab's builder code."""

    if path.suffix == ".json":
        importlib.reload(importlib.import_module(builder_module_name(path)))


def builder_module_name(path: Path) -> str:
    """Return the name of the Python module that holds a procedural prefab's builder."""

    return load_procedural_prefab(path).builder.partition(":")[0]
