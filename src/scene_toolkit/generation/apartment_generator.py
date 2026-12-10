"""Generates a random apartment layout from settings and a seed: walls, doors and windows.

The steps, each in its own module:
1. pick the rooms (room_program.py);
2. lay out the outline and the rooms (floor_plan.py);
3. place the doors (connections.py) and the windows (windows.py);
4. turn the plan to face a random way, and build the layout's walls around it (wall_builder.py);
5. choose which way each door opens, so a robot can open it from both sides.
The robot's check is handed in by the caller, since this toolkit knows nothing about robots.
A step that doesn't work out starts the whole plan again, with the same random generator, so the
same seed and settings always give the same apartment.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass, replace

from scene_toolkit.generation.apartment_settings import ApartmentSettings, draw
from scene_toolkit.generation.connections import PlannedDoor, plan_doors
from scene_toolkit.generation.floor_plan import FloorPlan, plan_floor
from scene_toolkit.generation.plan_geometry import Point, Turn, outline_sides
from scene_toolkit.generation.room_program import PlacedRoom, make_program
from scene_toolkit.generation.wall_builder import PlacedOpening, build_layout
from scene_toolkit.generation.windows import PlannedWindow, plan_windows
from scene_toolkit.layout.layout_file import Layout, Room

# Tells which doors of a layout a robot can open, given the spots in the rooms beside each door it comes from.
DoorCheck = Callable[[Layout, dict[str, list[Point]]], set[str]]


@dataclass(frozen=True)
class GeneratedApartment:
    """A generated layout, with its rooms (which the layout file doesn't hold) and how it came about."""

    layout: Layout
    rooms: list[PlacedRoom]
    seed: int
    tries: int  # How many plans were tried before this one worked.
    l_shape: bool
    window_sides: int
    front_door: str  # The id of the front door's opening.


def generate_apartment(
    settings: ApartmentSettings, seed: int, door_check: DoorCheck | None = None
) -> GeneratedApartment:
    """Generate one apartment, or raise a ValueError when the settings can't be met within the allowed tries."""

    rng = random.Random(seed)
    for tries in range(1, settings.max_tries + 1):
        plan = plan_floor(rng, make_program(rng, settings), settings)
        doors = plan_doors(rng, plan, settings) if plan else None
        wall_height = draw(rng, settings.wall_height)
        windows = plan_windows(rng, plan, doors, wall_height, settings) if doors else None
        if windows is None:
            continue

        turn = Turn(rng.randrange(4), rng.random() < 0.5)
        built = settle_doors(plan, doors, windows, turn, settings, wall_height, seed, door_check)
        if built:
            layout, rooms = built
            layout = replace(layout, rooms=[layout_room(room) for room in rooms])
            # The front door is planned before any back door, and an outside door has no second room.
            front_door = next(door.id for door in doors if door.rooms[1] is None)
            return GeneratedApartment(layout, rooms, seed, tries, plan.l_shape, len(plan.window_sides), front_door)

    raise ValueError(
        f"Seed {seed}: no apartment met the settings in {settings.max_tries} tries; "
        "try a larger outline, fewer rooms, or smaller minimum room sizes"
    )


def layout_room(room: PlacedRoom) -> Room:
    """Describe a placed room the way a layout file does."""

    return Room(room.name, room.kind, [(part.x0, part.y0, part.x1, part.y1) for part in room.parts])


def settle_doors(
    plan: FloorPlan,
    doors: list[PlannedDoor],
    windows: list[PlannedWindow],
    turn: Turn,
    settings: ApartmentSettings,
    wall_height: float,
    seed: int,
    door_check: DoorCheck | None,
) -> tuple[Layout, list[PlacedRoom]] | None:
    """Build the layout, trying each door's leaf choices in order until the robot can open every door.

    Returns None when some door can't be opened whichever way it hangs.
    """

    # Turn the plan, then shift it so its lowest corner sits at the origin.
    turned_blocks = [turn.rect(block) for block in plan.blocks]
    shift = (-min(block.x0 for block in turned_blocks), -min(block.y0 for block in turned_blocks))
    rooms = [replace(room, parts=tuple(turn.rect(part, shift) for part in room.parts)) for room in plan.rooms]
    outline = outline_sides([turn.rect(block, shift) for block in plan.blocks])
    centers = {room.name: room.main.center for room in rooms}

    picks = {door.id: 0 for door in doors}
    while True:
        openings = [turned_door(door, door.choices[picks[door.id]], turn, shift, settings) for door in doors]
        openings += [turned_window(window, turn, shift) for window in windows]
        layout = build_layout(
            [room.parts for room in rooms],
            outline,
            openings,
            (settings.outer_thickness, settings.inner_thickness),
            wall_height,
            seed,
        )
        if door_check is None:
            return layout, rooms

        # Every door the robot can't open gets its next choice, until one runs out of choices.
        spots = {door.id: [centers[name] for name in door.rooms if name] for door in doors}
        passing = door_check(layout, spots)
        failing = [door for door in doors if door.id not in passing]
        if not failing:
            return layout, rooms
        for door in failing:
            picks[door.id] += 1
            if picks[door.id] == len(door.choices):
                return None


def turned_door(
    door: PlannedDoor, choice: tuple[bool, bool], turn: Turn, shift: Point, settings: ApartmentSettings
) -> PlacedOpening:
    """Turn a planned door to its final place, hanging its leaf the chosen way."""

    hinge_at_start, opens_forward = choice
    facing = turn.point(door.doorway.facing)
    opens_toward = facing if opens_forward else (-facing[0], -facing[1])
    start, end = turned_point(door.doorway.start, turn, shift), turned_point(door.doorway.end, turn, shift)

    return PlacedOpening(door.id, "door", start, end, settings.door_height, 0.0, hinge_at_start, opens_toward)


def turned_window(window: PlannedWindow, turn: Turn, shift: Point) -> PlacedOpening:
    """Turn a planned window to its final place."""

    start, end = turned_point(window.opening.start, turn, shift), turned_point(window.opening.end, turn, shift)

    return PlacedOpening(window.id, "window", start, end, window.height, window.sill)


def turned_point(point: Point, turn: Turn, shift: Point) -> Point:
    """Turn a point of the plan and shift it."""

    x, y = turn.point(point)

    return x + shift[0], y + shift[1]
