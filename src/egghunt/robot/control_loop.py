"""Runs a controller against the simulation.

Every control tick it reads the world state, asks the controller for actuator
targets and hands them to the robot's actuators. The physics runs several small
steps between ticks, like a real robot's control loop running slower than the world.
"""

from collections.abc import Callable
from typing import Protocol

import mujoco

from egghunt.scene.scene_builder import ROBOT_PREFIX
from egghunt.world.sim_reader import read_world_state
from egghunt.world.world_state import WorldState

CONTROL_RATE = 50  # Control ticks per second.


class Controller(Protocol):
    """Anything that turns a world state into actuator targets, until it's finished."""

    finished: bool

    def update(self, world: WorldState) -> dict[str, float]: ...


def run_controller(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    controller: Controller,
    tracked: dict[str, str],
    max_seconds: float,
    after_tick: Callable[[], None] | None = None,
) -> WorldState:
    """Run the controller until it's finished or the time runs out, and return the last world state.

    tracked maps the body names of the task's objects to their kinds, for example {"egg1": "egg"}.
    after_tick is called after every tick, for example to redraw a viewer.
    """

    steps_per_tick = max(1, round(1 / (CONTROL_RATE * model.opt.timestep)))
    world = read_world_state(model, data, tracked)

    while not controller.finished and data.time < max_seconds:
        apply_targets(data, controller.update(world))
        mujoco.mj_step(model, data, nstep=steps_per_tick)
        world = read_world_state(model, data, tracked)

        if after_tick:
            after_tick()

    return world


def apply_targets(data: mujoco.MjData, targets: dict[str, float]) -> None:
    """Hand each target to the robot actuator with that name."""

    for name, value in targets.items():
        data.actuator(f"{ROBOT_PREFIX}{name}").ctrl[0] = value
