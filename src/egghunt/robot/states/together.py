"""Runs several states at once, like reaching with the arm while the lift lowers.

Each state must move different joints. Every state is updated until all of them are done at once: one that's done
early keeps holding its joints, and picks up again when its goal moves, like a reach that follows the turning wrist.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.state_machine import State
from egghunt.world.world_state import WorldState


class Together:
    """Runs its states side by side, and reports "done" once all of them are."""

    def __init__(self, *states: State) -> None:
        self.states = states

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Start every state."""

        for state in self.states:
            state.enter(memory, world)

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Update every state; report "done" once all of them report it in the same step."""

        outcomes = [state.update(memory, world) for state in self.states]

        return "done" if all(outcome == "done" for outcome in outcomes) else None
