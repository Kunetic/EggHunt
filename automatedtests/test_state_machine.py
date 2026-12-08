"""Tests for the state machine that runs the robot's behaviors."""

from dataclasses import dataclass

from egghunt.robot.state_machine import FAILED, FINISHED, StateMachine
from egghunt.world.world_events import DROP_SECONDS, DROPPED
from egghunt.world.world_state import RobotState, WorldState


@dataclass
class Memory:
    """A tiny memory, like HuntMemory, that records which states ran."""

    visited: list
    wheels: tuple = (0.0, 0.0)

    def next_commands(self) -> dict:
        return {"visited": len(self.visited)}


class Report:
    """A state that reports an outcome on its first update."""

    def __init__(self, outcome: str | None) -> None:
        self.outcome = outcome

    def enter(self, memory: Memory, world: WorldState) -> None:
        memory.visited.append(self.outcome)

    def update(self, memory: Memory, world: WorldState) -> str | None:
        return self.outcome


def world_at(time: float, holding: str | None = None) -> WorldState:
    robot = RobotState(
        x=0.0, y=0.0, yaw=0.0, lift=0.0, arm=0.0, gripper=0.0, grasp_point=(0.0, 0.0, 0.0), holding=holding
    )
    return WorldState(time=time, robot=robot, objects=[])


def test_flow_follows_outcomes_until_finished() -> None:
    flow = {"a": (Report("go_b"), {"go_b": "b"}), "b": (Report("done"), {"done": FINISHED})}
    machine = StateMachine(flow, "a", Memory([]))

    machine.update(world_at(0.0))
    machine.update(world_at(0.1))

    assert machine.finished and not machine.failed
    assert machine.memory.visited == ["go_b", "done"]


def test_unknown_outcome_fails_in_that_state() -> None:
    machine = StateMachine({"a": (Report("oops"), {"done": FINISHED})}, "a", Memory([]))

    machine.update(world_at(0.0))

    assert machine.current == FAILED and machine.failed_in == "a"


def test_state_that_takes_too_long_fails() -> None:
    machine = StateMachine({"a": (Report(None), {})}, "a", Memory([]))

    machine.update(world_at(0.0))
    machine.update(world_at(1000.0))

    assert machine.failed and machine.failed_in == "a"


def drop_the_egg(machine: StateMachine) -> None:
    """Hold an egg for a tick, then let it go long enough to count as dropped."""

    machine.update(world_at(0.0, holding="egg1"))
    machine.update(world_at(0.1))
    machine.update(world_at(0.1 + DROP_SECONDS))


def test_event_leaves_a_state_that_listens_for_it() -> None:
    flow = {"carry": (Report(None), {DROPPED: "recover"}), "recover": (Report(None), {})}
    machine = StateMachine(flow, "carry", Memory([]))

    drop_the_egg(machine)

    assert machine.current == "recover"


def test_event_is_ignored_by_a_state_that_does_not_listen() -> None:
    machine = StateMachine({"release": (Report(None), {"done": FINISHED})}, "release", Memory([]))

    drop_the_egg(machine)

    assert machine.current == "release"
