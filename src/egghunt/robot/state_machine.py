"""A small state machine that runs a robot behavior one tick at a time.

A behavior is a flow: a table of named states, each with the state that comes next
for each outcome. A state is any object with two methods:
- enter(memory, world), called once when the state starts;
- update(memory, world), called every tick, returning an outcome (like "done") when it's
  finished, or None while it's still busy.
An outcome without a next state, or a state that takes too long, ends the run as failed.
"""

from typing import Any, Protocol

from egghunt.world.world_state import WorldState

FINISHED = "finished"
FAILED = "failed"
STATE_TIMEOUT = 90.0  # Seconds a state may take before the run counts as failed.


class State(Protocol):
    """One step of a behavior."""

    def enter(self, memory: Any, world: WorldState) -> None: ...

    def update(self, memory: Any, world: WorldState) -> str | None: ...


# A flow maps each state's name to the state and to the next state's name for each outcome.
Flow = dict[str, tuple[State, dict[str, str]]]


class StateMachine:
    """Runs a flow from its first state until it finishes or fails."""

    def __init__(self, flow: Flow, first: str, memory: Any) -> None:
        self.flow = flow
        self.current = first
        self.memory = memory
        self.started = None  # World time when the current state started; None until it's entered.
        self.failed_in = None  # The state where the run failed, if it did.

    @property
    def finished(self) -> bool:
        """Tell whether the run is over, either finished or failed."""

        return self.current in (FINISHED, FAILED)

    @property
    def failed(self) -> bool:
        """Tell whether the run ended in failure."""

        return self.current == FAILED

    def update(self, world: WorldState) -> dict[str, float]:
        """Run the current state for one tick and return the actuator commands."""

        self.memory.wheels = (0.0, 0.0)
        if not self.finished:
            self.run_current_state(world)

        return self.memory.next_commands()

    def run_current_state(self, world: WorldState) -> None:
        """Enter the current state if it's new, update it, and move on when it's finished."""

        state, next_states = self.flow[self.current]
        if self.started is None:
            self.started = world.time
            state.enter(self.memory, world)

        outcome = state.update(self.memory, world)
        if outcome is not None:
            self.go_to(next_states.get(outcome, FAILED))
        elif world.time - self.started > STATE_TIMEOUT:
            self.go_to(FAILED)

    def go_to(self, name: str) -> None:
        """Switch to another state; it's entered on the next tick."""

        if name == FAILED:
            self.failed_in = self.current
        self.current = name
        self.started = None
