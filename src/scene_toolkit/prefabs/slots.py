"""Finds a prefab's slots: named places where other things can go, like a table top or a drawer's inside.

A slot is a box-shaped site whose name starts with "slot_", for example "slot_top".
MJCF prefabs list them in their file; builders add them in code.
The slot box's bottom face is where things stand, and its height is the room above it.
Slots are in site group 4, which viewers hide unless asked.
"""

import math
from dataclasses import dataclass

import mujoco
import numpy as np

SLOT_PREFIX = "slot_"
SLOT_GROUP = 4  # Site group for slots; viewers hide it unless asked, so slots don't clutter the view.
SLOT_COLOR = [0.3, 0.8, 0.3, 0.2]  # See-through green, for when slots are shown.


@dataclass(frozen=True)
class Slot:
    """A box-shaped place, with its middle, its turn and its half sizes.

    Positions are in meters; rotation is a 3x3 matrix.
    """

    name: str
    center: np.ndarray
    rotation: np.ndarray
    half_size: np.ndarray
    moving_part: str | None = None  # The prefab's body the slot sits on when that can move, like a drawer.

    def placed(self, position: tuple[float, float, float], yaw: float) -> "Slot":
        """Return the slot as it ends up when its prefab is placed at a position, turned by a yaw.

        Yaw is in radians.
        """

        turn = np.array([[math.cos(yaw), -math.sin(yaw), 0.0], [math.sin(yaw), math.cos(yaw), 0.0], [0.0, 0.0, 1.0]])

        center = np.asarray(position) + turn @ self.center
        return Slot(self.name, center, turn @ self.rotation, self.half_size, self.moving_part)


def find_slots(prefab: mujoco.MjSpec) -> dict[str, Slot]:
    """Return a prefab's slots by name, measured from the prefab's own origin.

    A slot can sit on a moving part, like a drawer; it's measured with every joint at its start,
    and it names the body it sits on.
    """

    # Compile the prefab on its own and work out where all its parts are.
    model = prefab.copy().compile()
    data = mujoco.MjData(model)
    mujoco.mj_kinematics(model, data)

    # Collect every box-shaped site named like a slot.
    slots = {}
    for index in range(model.nsite):
        name = model.site(index).name
        if name.startswith(SLOT_PREFIX):
            if model.site_type[index] != mujoco.mjtGeom.mjGEOM_BOX:
                raise ValueError(f"Slot site '{name}' must be a box")
            slot_name = name.removeprefix(SLOT_PREFIX)
            rotation = data.site_xmat[index].reshape(3, 3).copy()
            body = model.site_bodyid[index]
            moving_part = model.body(body).name if moves(model, body) else None
            center, half_size = data.site_xpos[index].copy(), model.site_size[index].copy()
            slots[slot_name] = Slot(slot_name, center, rotation, half_size, moving_part)

    return slots


def moves(model: mujoco.MjModel, body: int) -> bool:
    """Tell whether a body can move within its prefab: it, or a body it hangs from, has a joint.

    The prefab's top body doesn't count: a joint there, like a basket's free joint, moves the whole prefab.
    """

    while model.body_parentid[body] != 0:
        if model.body_jntnum[body]:
            return True
        body = model.body_parentid[body]

    return False


def add_slot(body: mujoco.MjsBody, slot_name: str, center: tuple, half_size: tuple) -> None:
    """Add a slot to a prefab's body: a hidden box-shaped site marking room where things can be put.

    The site is named "slot_" plus the slot's name. Center and half sizes are in meters, in the body's frame.
    """

    body.add_site(
        name=f"{SLOT_PREFIX}{slot_name}",
        type=mujoco.mjtGeom.mjGEOM_BOX,
        pos=list(center),
        size=list(half_size),
        group=SLOT_GROUP,
        rgba=SLOT_COLOR,
    )
