"""A first, simple task: pick up one egg lying on a table, close to the table's edge.

It places the egg and tells the controller from which side to reach for it.
The full egg placer, with hiding spots, comes later.
"""

import math
from dataclasses import dataclass

import mujoco

from egghunt.layout.layout_file import Furniture
from egghunt.scene.egg import EGG_RADIUS, add_egg

EGG_ID = "egg1"
EDGE_INSET = 0.1  # Meters between the table's edge and the egg's center.
DROP_HEIGHT = 0.005  # Meters above the table top, so the egg settles onto it.


@dataclass(frozen=True)
class TableEgg:
    """Where the egg starts, and the level direction to reach toward it, as a unit vector."""

    egg_id: str
    position: tuple[float, float, float]
    approach: tuple[float, float]


def place_egg_on_table(scene: mujoco.MjSpec, table: Furniture) -> TableEgg:
    """Put an egg on a table, near the middle of one long edge.

    The robot reaches across that edge, toward the table's middle.
    """

    _, depth, height = table.size
    angle = math.radians(table.rotation)

    # The egg lies near the edge on the table's own -y side; reaching in means moving along the table's +y.
    inward = (-math.sin(angle), math.cos(angle))
    distance = depth / 2 - EDGE_INSET
    position = (table.x - inward[0] * distance, table.y - inward[1] * distance, height + EGG_RADIUS + DROP_HEIGHT)

    add_egg(scene, EGG_ID, position)

    return TableEgg(EGG_ID, position, inward)
