"""Functions that work out where a state should go, from the memory and the world state.

States take these instead of fixed numbers, because targets like an egg's position
are only known while the robot runs.
"""

from collections.abc import Callable

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.stretch_geometry import ARM_MAX, ARM_SIDE_REACH, GRASP_ABOVE_LIFT
from egghunt.world.world_state import WorldState

PointFn = Callable[[HuntMemory, WorldState], tuple[float, float, float]]
NumberFn = Callable[[HuntMemory, WorldState], float]

STANCE_EXTENSION = 0.25  # How far we plan to extend the arm, which sets where the robot parks.


def glide(target: float, goal: float, step: float) -> float:
    """Move a target toward its goal by at most one step, so a joint moves at a steady speed."""

    return target + max(-step, min(step, goal - target))


def egg_position(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """The position of the egg being fetched."""

    return world.find(memory.egg_id).position


def basket_position(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """The position of the basket, on the floor at its middle."""

    return world.find(memory.basket_id).position


def lever_position(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """The spot to press on the lever of the door being opened, on the side it's pushed from."""

    return world.find_door(memory.door_id).lever_on_push_side()


def fixed(value: float) -> NumberFn:
    """A number that's always the same."""

    return lambda memory, world: value


def beside(point: PointFn) -> PointFn:
    """Where the robot should park to reach a spot: an arm's length back from it, against the reach direction."""

    def stance(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
        x, y, _ = point(memory, world)
        distance = ARM_SIDE_REACH + STANCE_EXTENSION

        return x - memory.approach[0] * distance, y - memory.approach[1] * distance, 0.0

    return stance


def height_above(point: PointFn, clearance: float) -> NumberFn:
    """A height some distance above a spot."""

    return lambda memory, world: point(memory, world)[2] + clearance


def raised_by(rise: float) -> NumberFn:
    """A height some distance above where the grasp point is now, with the wrist straight."""

    return lambda memory, world: world.robot.lift + GRASP_ABOVE_LIFT + rise


def reach_to(point: PointFn, past: float = 0.0) -> NumberFn:
    """How far to extend the arm so the grasp point ends up right above a spot, or some distance past it."""

    def extension(memory: HuntMemory, world: WorldState) -> float:
        x, y, _ = point(memory, world)
        robot = world.robot
        sideways = (x - robot.x) * memory.approach[0] + (y - robot.y) * memory.approach[1]

        return min(max(sideways + past - ARM_SIDE_REACH, 0.0), ARM_MAX)

    return extension
