"""Works out where each egg lies and from which side the robot should reach for it.

An egg lies in a slot, like a table's top. The robot reaches in across the slot edge
nearest to the egg, straight toward the slot's middle, so the reach is as short as it can be.
An egg in a drawer is fetched from the drawer's front instead, once the drawer is pulled open;
its target names the drawer. An egg lying on the floor can be reached from any side: the robot picks one when it
sets off for it.
"""

from dataclasses import dataclass

import numpy as np

from egghunt.prefabs.egg import EGG_RADIUS
from scene_toolkit.layout.placed_objects import FloorAnchor, ObjectAnchor, PlacedObject
from scene_toolkit.scene.scene_builder import BuiltScene

EGG_PREFAB = "egg"  # The prefab a task uses for eggs.

# For each slot edge, the direction pointing inward from it, in the slot's own frame.
INWARD_FROM_EDGE = {"+x": (-1.0, 0.0), "-x": (1.0, 0.0), "+y": (0.0, -1.0), "-y": (0.0, 1.0)}


@dataclass(frozen=True)
class EggTarget:
    """Where an egg's middle starts, and the level direction to reach toward it, as a unit vector.

    drawer is the body name of the drawer the egg lies in, or None when it lies on something fixed.
    on_floor tells an egg lying on the floor; its approach is only a stand-in, as it's reached from any side.
    """

    egg_id: str
    position: tuple[float, float, float]
    approach: tuple[float, float]
    drawer: str | None = None
    on_floor: bool = False


def find_egg_targets(scene: BuiltScene, objects: list[PlacedObject]) -> list[EggTarget]:
    """Return a target for every egg among the objects, in the order they're listed."""

    return [egg_target(scene, item) for item in objects if item.prefab == EGG_PREFAB]


def egg_target(scene: BuiltScene, egg: PlacedObject) -> EggTarget:
    """Return where an egg lies and the direction to reach for it."""

    anchor = egg.anchor
    base = scene.objects[egg.id].position
    position = (base[0], base[1], base[2] + EGG_RADIUS)
    if isinstance(anchor, FloorAnchor):
        return EggTarget(egg.id, position, (1.0, 0.0), on_floor=True)
    if not isinstance(anchor, ObjectAnchor) or anchor.slot is None:
        raise ValueError(
            f"Egg {egg.id} must lie on the floor or in a slot, like a table's top, for the robot to reach it"
        )

    slot = scene.objects[anchor.object].slots[anchor.slot]

    approach = reach_direction(slot.center, slot.rotation, slot.half_size, base)
    drawer = f"{anchor.object}/{slot.moving_part}" if slot.moving_part else None

    return EggTarget(egg.id, position, approach, drawer)


def reach_direction(
    center: np.ndarray, rotation: np.ndarray, half_size: np.ndarray, point: tuple[float, float, float]
) -> tuple[float, float]:
    """Return the level direction from the slot edge nearest to a point, inward across the slot."""

    # Measure the point in the slot's own frame, and how far it is from each edge.
    local = rotation.T @ (np.asarray(point) - center)
    distances = {
        "+x": half_size[0] - local[0],
        "-x": half_size[0] + local[0],
        "+y": half_size[1] - local[1],
        "-y": half_size[1] + local[1],
    }
    nearest = min(distances, key=distances.get)

    # Turn the inward direction from the slot's frame into the world's.
    inward = rotation @ np.array([*INWARD_FROM_EDGE[nearest], 0.0])

    return float(inward[0]), float(inward[1])
