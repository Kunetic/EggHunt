"""Functions that work out where a state should go, from the memory and the world state.

States take these instead of fixed numbers, because targets like an egg's position
are only known while the robot runs.
"""

import math
from collections.abc import Callable

from egghunt.prefabs.robot_basket import DROP_SPOTS, is_inside_robot_basket, to_world
from egghunt.robot.door_crossing import passage, press_spot, pull_grip_spot
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.stretch_geometry import ARM_MAX, ARM_SIDE_REACH, GRASP_ABOVE_LIFT
from egghunt.world.world_state import WorldState

PointFn = Callable[[HuntMemory, WorldState], tuple[float, float, float]]
NumberFn = Callable[[HuntMemory, WorldState], float]

STANCE_EXTENSION = 0.25  # How far we plan to extend the arm, which sets where the robot parks.
HANDLE_GRIP_SHIFT = 0.008  # Meters in front of a drawer handle's bar middle to grip it at.


def glide(target: float, goal: float, step: float) -> float:
    """Move a target toward its goal by at most one step, so a joint moves at a steady speed."""

    return target + max(-step, min(step, goal - target))


def egg_position(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """The position of the egg being fetched."""

    return world.find(memory.egg_id).position


def lever_position(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """The spot to press on the lever of the door being opened, on the side it's pushed from (see
    door_crossing.press_spot)."""

    return press_spot(world.find_door(memory.door_id))


def past_lever(past: float) -> PointFn:
    """A spot some distance past the lever of the door being opened, toward the door."""

    def spot(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
        door = world.find_door(memory.door_id)
        x, y, z = press_spot(door)
        return x + door.opens_to[0] * past, y + door.opens_to[1] * past, z

    return spot


def pull_lever_position(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """Where the hand grips the lever of the door being pulled open, on the side it's pulled from, where it is now
    (see door_crossing.pull_grip_spot)."""

    return pull_grip_spot(world.find_door(memory.door_id))


def past_pull_lever(past: float) -> PointFn:
    """A spot some distance past the lever of the door being pulled open, toward the door; back from it when
    negative."""

    def spot(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
        door = world.find_door(memory.door_id)
        x, y, z = pull_grip_spot(door)
        return x - door.opens_to[0] * past, y - door.opens_to[1] * past, z

    return spot


def leaf_spot(from_edge: float, out: float) -> PointFn:
    """A spot by the leaf of the door being opened: some distance in from its free edge (outside it when negative),
    and out in front of the face it's pulled from (behind the leaf when negative), on the floor."""

    def spot(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
        return *world.find_door(memory.door_id).leaf_point(from_edge, out), 0.0

    return spot


def beyond_door(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """The spot past the doorway of the door being pulled open, on the side it's pushed from, where driving through
    it from the side it's pulled from ends."""

    return *passage(world.find_door(memory.door_id), pushing=False)[1], 0.0


def grip_spot(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """Where the grasp point goes to grip the handle of the drawer being opened, where it is now.

    It's a little in front of the bar's middle, so the gripper's body stays clear of the drawer behind the bar.
    """

    drawer = world.find_drawer(memory.drawer_id)
    x, y, z = drawer.handle
    return x + drawer.pull[0] * HANDLE_GRIP_SHIFT, y + drawer.pull[1] * HANDLE_GRIP_SHIFT, z


def shut_grip_spot(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """Where the grasp point goes to grip the handle of the drawer being opened, when the drawer is shut."""

    return world.find_drawer(memory.drawer_id).shut(grip_spot(memory, world))


def drawer_front(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """The middle of the top edge of the drawer front's outer face, where it is now."""

    drawer = world.find_drawer(memory.drawer_id)
    return drawer.front[0], drawer.front[1], drawer.top


def furniture_face(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """Where the middle of the top edge of the drawer's front is when the drawer is shut."""

    return world.find_drawer(memory.drawer_id).shut(drawer_front(memory, world))


def drop_spot(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
    """The spot in the robot's basket, on its floor, to set the memory's egg down at: the one furthest from the
    eggs already in the basket."""

    robot = world.robot
    others = [
        world.find(egg_id).position
        for egg_id in memory.approaches
        if egg_id != memory.egg_id
        and is_inside_robot_basket(world.find(egg_id).position, robot.basket_floor, robot.yaw)
    ]
    spots = [to_world(spot, robot.basket_floor, robot.yaw) for spot in DROP_SPOTS]

    def room(spot: tuple[float, float, float]) -> float:
        return min((math.dist(spot[:2], egg[:2]) for egg in others), default=0.0)

    return max(spots, key=room)


def lowering_held_egg_to(height: NumberFn) -> NumberFn:
    """The grasp point's height that brings the middle of the egg in the hand to a height,
    measured from where the egg and the grasp point are now."""

    def grasp_height(memory: HuntMemory, world: WorldState) -> float:
        egg_height = world.find(memory.egg_id).position[2]
        return world.robot.grasp_point[2] + height(memory, world) - egg_height

    return grasp_height


def highest(*heights: NumberFn) -> NumberFn:
    """The highest of some heights."""

    return lambda memory, world: max(height(memory, world) for height in heights)


def fixed(value: float) -> NumberFn:
    """A number that's always the same."""

    return lambda memory, world: value


def beside(
    point: PointFn, extension: float = STANCE_EXTENSION, side_reach: float = ARM_SIDE_REACH, forward: float = 0.0
) -> PointFn:
    """Where the robot should park to reach a spot: an arm's length back from it, against the reach direction.

    The arm's length is its extension plus the grasp point's sideways reach with the arm pulled in.
    forward is how far the grasp point lies ahead of the base's center, like with the wrist turned.
    The robot faces with its arm toward the reach direction, so it faces the reach direction turned to the left.
    """

    def stance(memory: HuntMemory, world: WorldState) -> tuple[float, float, float]:
        x, y, _ = point(memory, world)
        distance = side_reach + extension
        reach_x, reach_y = memory.approach
        ahead_x, ahead_y = -reach_y, reach_x

        return x - reach_x * distance - ahead_x * forward, y - reach_y * distance - ahead_y * forward, 0.0

    return stance


def toward_egg(memory: HuntMemory, world: WorldState, egg_id: str) -> tuple[float, float]:
    """The level direction from the robot to an egg: the way to reach for one lying on the floor, so the robot parks
    on the side it comes from."""

    x, y, _ = world.find(egg_id).position
    distance = math.hypot(x - world.robot.x, y - world.robot.y)
    if distance == 0.0:
        return memory.approaches[egg_id]

    return (x - world.robot.x) / distance, (y - world.robot.y) / distance


def roll_across_egg(memory: HuntMemory, world: WorldState) -> float:
    """The wrist roll, with the hand pointing down, that has the fingers close across the egg being fetched, on its
    width rather than its length.

    Pointing down with no roll, the fingers spread along the robot's forward direction; a positive roll turns that
    clockwise, seen from above. The egg and the fingers are the same either way round, so the roll stays within a
    quarter turn either way.
    """

    axis_x, axis_y = world.find(memory.egg_id).long_axis
    across = math.atan2(axis_y, axis_x) + math.pi / 2
    roll = world.robot.yaw - across

    return (roll + math.pi / 2) % math.pi - math.pi / 2


def height_above(point: PointFn, clearance: float) -> NumberFn:
    """A height some distance above a spot."""

    return lambda memory, world: point(memory, world)[2] + clearance


def raised_by(rise: float) -> NumberFn:
    """A height some distance above where the grasp point is now, with the wrist straight."""

    return lambda memory, world: world.robot.lift + GRASP_ABOVE_LIFT + rise


def pulled_open(short: float, room: float = 0.0) -> NumberFn:
    """An arm extension that pulls the drawer being opened out as far as it goes, less some distance,
    from where the arm's target is now, but with the arm still out by some room: a drawer deeper than that stays
    partly in."""

    def extension(memory: HuntMemory, world: WorldState) -> float:
        drawer = world.find_drawer(memory.drawer_id)
        return max(memory.targets["arm"] - (drawer.max_opening - drawer.opening - short), room)

    return extension


def reach_from_grasp(point: PointFn, past: float = 0.0) -> NumberFn:
    """How far to extend the arm so the grasp point ends up right above a spot, or some distance past it,
    measured from where the grasp point is now, which suits any pose of the hand."""

    def extension(memory: HuntMemory, world: WorldState) -> float:
        x, y, _ = point(memory, world)
        grasp_x, grasp_y, _ = world.robot.grasp_point
        sideways = (x - grasp_x) * memory.approach[0] + (y - grasp_y) * memory.approach[1]

        return min(max(world.robot.arm + sideways + past, 0.0), ARM_MAX)

    return extension


def no_further_than(extension: NumberFn) -> NumberFn:
    """An arm extension, unless the arm's target now is shorter: then the arm stays where it is."""

    return lambda memory, world: min(extension(memory, world), memory.targets["arm"])


def shorter(*extensions: NumberFn) -> NumberFn:
    """The shortest of some arm extensions."""

    return lambda memory, world: min(extension(memory, world) for extension in extensions)


def reach_to(point: PointFn, past: float = 0.0) -> NumberFn:
    """How far to extend the arm so the grasp point ends up right above a spot, or some distance past it."""

    def extension(memory: HuntMemory, world: WorldState) -> float:
        x, y, _ = point(memory, world)
        robot = world.robot
        sideways = (x - robot.x) * memory.approach[0] + (y - robot.y) * memory.approach[1]

        return min(max(sideways + past - ARM_SIDE_REACH, 0.0), ARM_MAX)

    return extension
