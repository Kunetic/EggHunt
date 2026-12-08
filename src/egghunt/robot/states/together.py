"""Runs several states at once, like reaching with the arm while the lift lowers.

Each state must move different joints. A state that's done stops being updated.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.state_machine import State
from egghunt.world.world_state import WorldState


class Together:
    """Runs its states side by side, and reports "done" once all of them have."""

    def __init__(self, *states: State) -> None:
        self.states = states
        self.running: list[State] = []

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Start every state."""

        self.running = list(self.states)
        for state in self.running:
            state.enter(memory, world)

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Update the states still running; report "done" once none is left."""

        self.running = [state for state in self.running if state.update(memory, world) != "done"]

        return None if self.running else "done"
