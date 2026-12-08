"""Loads prefabs and places them in a scene.

Loading turns a prefab file into a fresh model specification (MjSpec), with the scene's
settings merged into the prefab's own. Every load gives a new copy, because placing a
prefab moves its parts into the scene.

Placing puts the prefab's top body into the scene under an id, like "table1".
The top body gets that id as its name, and every other named part gets it as a prefix,
like "cabinet1/drawer_1". Whether the prefab is fixed or moves freely is up to the prefab:
one that has a free joint on its top body can be pushed around, one without stays put.
"""

from dataclasses import dataclass
from pathlib import Path

import mujoco

from scene_toolkit.prefabs.procedural_prefab import find_builder, load_procedural_prefab
from scene_toolkit.prefabs.slots import Slot, find_slots
from scene_toolkit.scene.rotations import yaw_to_quat


@dataclass(frozen=True)
class PlacedPrefab:
    """A prefab in a scene: its id, where it was put, and its slots as they ended up in the scene."""

    id: str
    position: tuple[float, float, float]
    yaw: float  # Radians.
    slots: dict[str, Slot]


def load_prefab(path: Path, params: dict | None = None) -> mujoco.MjSpec:
    """Load a prefab file, with some of its settings changed.

    Only procedural prefabs have settings; their file lists which ones there are.
    """

    params = params or {}
    if path.suffix == ".json":
        prefab = build_procedural_prefab(path, params)
    elif params:
        raise ValueError(f"Prefab {path.stem} has no settings to change")
    else:
        prefab = mujoco.MjSpec.from_file(str(path))

    top_bodies = prefab.worldbody.bodies
    if len(top_bodies) != 1:
        raise ValueError(f"Prefab {path.stem} must have exactly one top body, not {len(top_bodies)}")

    return prefab


def build_procedural_prefab(path: Path, params: dict) -> mujoco.MjSpec:
    """Run a procedural prefab's builder with its default settings, changed by params."""

    procedural = load_procedural_prefab(path)
    unknown = sorted(set(params) - set(procedural.params))
    if unknown:
        raise ValueError(f"Prefab {path.stem} has no settings {unknown}")

    build = find_builder(procedural.builder)

    return build(**{**procedural.params, **params})


def place_prefab(
    scene: mujoco.MjSpec, prefab: mujoco.MjSpec, prefab_id: str, position: tuple[float, float, float], yaw: float
) -> PlacedPrefab:
    """Put a freshly loaded prefab into the scene at a position, turned around the vertical axis.

    Yaw is in radians.
    """

    # Measure the slots first: placing moves the prefab's parts out of its own specification.
    slots = {name: slot.placed(position, yaw) for name, slot in find_slots(prefab).items()}

    # Attach the top body to a frame at the spot, naming its parts after the id.
    frame = scene.worldbody.add_frame(pos=list(position), quat=yaw_to_quat(yaw))
    top_body = frame.attach_body(prefab.worldbody.bodies[0], f"{prefab_id}/", "")
    top_body.name = prefab_id

    return PlacedPrefab(prefab_id, position, yaw, slots)
