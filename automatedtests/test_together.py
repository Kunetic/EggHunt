"""Tests for running several states at once."""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.together import Together
from egghunt.world.world_state import RobotState, WorldState


class Scripted:
    """A state that reports the outcomes it's given, one per update, and counts its updates."""

    def __init__(self, *outcomes: str | None) -> None:
        self.outcomes = list(outcomes)
        self.updates = 0

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        self.updates += 1
        return self.outcomes.pop(0)


def run(together: Together, steps: int) -> list[str | None]:
    memory = HuntMemory(eggs_left=[], approaches={})
    robot = RobotState(x=0.0, y=0.0, yaw=0.0, lift=0.0, arm=0.0, gripper=0.0, grasp_point=(0.0, 0.0, 0.0))
    world = WorldState(time=0.0, robot=robot, objects=[])
    together.enter(memory, world)
    return [together.update(memory, world) for _ in range(steps)]


def test_done_once_all_are_done_together() -> None:
    assert run(Together(Scripted("done", "done"), Scripted(None, "done")), 2) == [None, "done"]


def test_state_done_early_keeps_being_updated_and_can_pick_up_again() -> None:
    # Like a reach that follows the turning wrist: done at first, then its goal moves away while the wrist turns.
    reach = Scripted("done", None, "done")
    wrist = Scripted(None, None, "done")

    assert run(Together(reach, wrist), 3) == [None, None, "done"]
    assert reach.updates == 3
