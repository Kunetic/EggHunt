"""Lets the arm go slack while another state runs, like the fingers opening around a door's lever.

The arm's target follows the arm wherever it's pushed, so the arm pushes nothing: letting go of a lever it was still
pressing on would jolt the door.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.state_machine import State
from egghunt.world.world_state import WorldState


class SlackArm:
    """Runs a state with the arm slack."""

    def __init__(self, state: State) -> None:
        self.state = state

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        self.state.enter(memory, world)

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Run the state, keeping the arm's target where the arm is; report what the state reports."""

        outcome = self.state.update(memory, world)
        # After the state, so the arm stays slack even when the state steers it.
        memory.targets["arm"] = world.robot.arm

        return outcome
