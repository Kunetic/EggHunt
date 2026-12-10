"""Tells what a prefab is like without placing it: its footprint, its height, its slots and whether it moves freely.

Placing things needs this: an object is pushed against a wall by its back edge,
a mug is put in a table's top slot, and the editor draws each object's footprint.
The catalog works it out once per prefab and settings, by compiling the prefab on its own.
It also holds the materials prefabs and scenes may use, when the project has any.
"""

import json
from dataclasses import dataclass

import mujoco
import numpy as np

from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.prefabs.prefab_loader import load_prefab
from scene_toolkit.prefabs.procedural_prefab import load_procedural_prefab
from scene_toolkit.prefabs.slots import Slot, find_slots
from scene_toolkit.scene.materials import MaterialLibrary
from scene_toolkit.scene.wall_geometry import Box

# The corners of a unit box, for turning a shape's bounding box into points.
BOX_CORNERS = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], dtype=float)


@dataclass(frozen=True)
class PrefabInfo:
    """What a prefab is like, measured from its own origin with every joint at its start.

    The footprint is the area its touching parts cover on the floor: (min x, max x, min y, max y), in meters.
    Parts are the boxes around each touching part, in the prefab's own frame, so a table is a top and four legs
    rather than one block: something can go under it, but not into a leg.
    """

    footprint: tuple[float, float, float, float]
    height: float
    slots: dict[str, Slot]
    movable: bool  # True when its top body has a free joint, so it can be picked up or pushed around.
    parts: tuple[Box, ...] = ()


class PrefabCatalog:
    """Loads prefabs by name and describes them, remembering each description."""

    def __init__(self, library: PrefabLibrary, materials: MaterialLibrary | None = None) -> None:
        self.library = library
        self.materials = materials
        self.known: dict[str, PrefabInfo] = {}

    def names(self) -> list[str]:
        """Return the names of all prefabs in the library."""

        return self.library.names()

    def load(self, name: str, params: dict | None = None) -> mujoco.MjSpec:
        """Load a fresh copy of a prefab, with some of its settings changed."""

        return load_prefab(self.library.find(name), params)

    def default_params(self, name: str) -> dict:
        """Return a prefab's settings and their default values; MJCF prefabs have none."""

        path = self.library.find(name)

        return load_procedural_prefab(path).params if path.suffix == ".json" else {}

    def describe(self, name: str, params: dict | None = None) -> PrefabInfo:
        """Return what a prefab with these settings is like."""

        key = f"{name} {json.dumps(params or {}, sort_keys=True)}"
        if key not in self.known:
            self.known[key] = measure_prefab(self.load(name, params))

        return self.known[key]


def measure_prefab(prefab: mujoco.MjSpec) -> PrefabInfo:
    """Measure a freshly loaded prefab."""

    slots = find_slots(prefab)
    model = prefab.compile()
    data = mujoco.MjData(model)
    mujoco.mj_kinematics(model, data)

    # Collect the corners of every touching part's bounding box, where they are in the prefab.
    corners = []
    for geom in range(model.ngeom):
        if model.geom_contype[geom] == 0 and model.geom_conaffinity[geom] == 0:
            continue
        center, half_size = model.geom_aabb[geom, :3], model.geom_aabb[geom, 3:]
        rotation = data.geom_xmat[geom].reshape(3, 3)
        corners.append((center + BOX_CORNERS * half_size) @ rotation.T + data.geom_xpos[geom])
    if not corners:
        raise ValueError("A prefab needs at least one part that touches things")

    points = np.concatenate(corners)
    low, high = points.min(axis=0), points.max(axis=0)
    footprint = (float(low[0]), float(high[0]), float(low[1]), float(high[1]))
    parts = tuple(box_around(part) for part in corners)

    return PrefabInfo(footprint, float(high[2]), slots, has_free_joint(model), parts)


def box_around(points: np.ndarray) -> Box:
    """Return the upright box around some points, lined up with the prefab's axes."""

    low, high = points.min(axis=0), points.max(axis=0)
    center = (low + high) / 2
    half_size = (high - low) / 2

    return Box(tuple(float(value) for value in center), tuple(float(value) for value in half_size), 0.0)


def has_free_joint(model: mujoco.MjModel) -> bool:
    """Tell whether the prefab's top body can move freely."""

    top_body = 1  # Body 0 is the world.
    first_joint = model.body_jntadr[top_body]

    return model.body_jntnum[top_body] > 0 and model.jnt_type[first_joint] == mujoco.mjtJoint.mjJNT_FREE
