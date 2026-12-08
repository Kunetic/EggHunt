"""Places an egg on a table, close to the table's edge, where the robot can reach it.

It also tells the controller from which side to reach for the egg.
The egg goes on the table's top slot, so any furniture with a top can hold it.
The full egg placer, with hiding spots, comes later.
"""

from dataclasses import dataclass

import mujoco

from egghunt.prefabs.egg import EGG_RADIUS
from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.prefabs.prefab_loader import PlacedPrefab, load_prefab, place_prefab

EDGE_INSET = 0.1  # Meters between the table's edge and the egg's center.
DROP_HEIGHT = 0.005  # Meters above the table top, so the egg settles onto it.


@dataclass(frozen=True)
class TableEgg:
    """Where the egg starts, and the level direction to reach toward it, as a unit vector."""

    egg_id: str
    position: tuple[float, float, float]
    approach: tuple[float, float]


def place_egg_on_table(scene: mujoco.MjSpec, library: PrefabLibrary, egg_id: str, table: PlacedPrefab) -> TableEgg:
    """Put an egg on a table's top, near the middle of one long edge.

    The robot reaches across that edge, toward the table's middle.
    """

    top = table.slots.get("top")
    if top is None:
        raise ValueError(f"Egg {egg_id} can't go on {table.id}: it has no top")

    # The egg lies near the top's edge on its own -y side; reaching in means moving along its +y.
    inward = (float(top.rotation[0, 1]), float(top.rotation[1, 1]))
    distance = top.half_size[1] - EDGE_INSET
    surface = top.center[2] - top.half_size[2]
    x, y = top.center[0] - inward[0] * distance, top.center[1] - inward[1] * distance
    base = (float(x), float(y), float(surface + DROP_HEIGHT))
    position = (base[0], base[1], base[2] + EGG_RADIUS)

    place_prefab(scene, load_prefab(library.find("egg")), egg_id, base, 0.0)

    return TableEgg(egg_id, position, inward)
