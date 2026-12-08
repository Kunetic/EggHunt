"""Latches the doors in a running simulation, by rule instead of by modeling a latch bolt.

A latched door's hinge is held shut by an equality constraint (see doors.py). Pressing the lever far enough
pulls the latch: the constraint is switched off, and the leaf can swing. When the leaf is back shut
and the lever is up again, the latch catches, and the constraint is switched on. The lever itself, and
everything that pushes it or the leaf, is ordinary contact physics.

Call update after every few simulation steps; it only flips the constraints.
"""

import math
from dataclasses import dataclass

import mujoco

UNLATCH_ANGLE = math.radians(30)  # How far the lever must be pressed to pull the latch.
LEVER_UP_ANGLE = math.radians(5)  # The lever counts as let go below this.
SHUT_ANGLE = math.radians(1.5)  # The leaf counts as shut below this, so the latch can catch.


@dataclass(frozen=True)
class DoorLatch:
    """Where one door's hinge and lever angles are in qpos, and its latch constraint."""

    name: str
    hinge: int  # qpos address of the leaf's hinge.
    lever: int  # qpos address of the lever's spindle.
    constraint: int  # Equality constraint id.


def find_door_latches(model: mujoco.MjModel) -> list[DoorLatch]:
    """Find every door with a leaf in a model, by the "<door>/latch" constraints doors.py adds."""

    latches = []
    for constraint in range(model.neq):
        name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_EQUALITY, constraint) or ""
        if not name.endswith("/latch"):
            continue

        door = name.removesuffix("/latch")
        hinge = model.joint(f"{door}/hinge").qposadr[0]
        lever = model.joint(f"{door}/lever_turn").qposadr[0]
        latches.append(DoorLatch(door, int(hinge), int(lever), constraint))

    return latches


def update_latches(data: mujoco.MjData, latches: list[DoorLatch]) -> None:
    """Pull the latch of every door whose lever is pressed, and let it catch on every shut door with its lever up."""

    for latch in latches:
        lever = data.qpos[latch.lever]
        latched = bool(data.eq_active[latch.constraint])
        if latched and lever > UNLATCH_ANGLE:
            data.eq_active[latch.constraint] = 0
        elif not latched and lever < LEVER_UP_ANGLE and abs(data.qpos[latch.hinge]) < SHUT_ANGLE:
            data.eq_active[latch.constraint] = 1


def is_latched(data: mujoco.MjData, latch: DoorLatch) -> bool:
    """Tell whether a door's latch holds it shut."""

    return bool(data.eq_active[latch.constraint])
