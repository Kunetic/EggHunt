"""Tests for the random apartment generator: repeatable, valid layouts whose rooms are reachable, lit and
sized within the settings, with doors the robot can open."""

from pathlib import Path

import mujoco
import pytest

from egghunt.robot.door_access import robot_door_check
from scene_toolkit.generation.apartment_generator import GeneratedApartment, generate_apartment
from scene_toolkit.generation.apartment_settings import load_settings
from scene_toolkit.generation.corner_rooms import forms_l, wrapped_room
from scene_toolkit.generation.plan_geometry import Rect, outline_sides, rooms_shared_stretch
from scene_toolkit.generation.room_program import PlacedRoom, min_width, shortest_door_wall
from scene_toolkit.layout.layout_file import Layout, Node, Opening, Wall, check_layout, layout_to_dict
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.scene.scene_builder import build_scene

SETTINGS_FILE = Path(__file__).parent.parent / "data" / "generator_settings" / "apartment.json"
SETTINGS = load_settings(SETTINGS_FILE)
SEEDS = range(100)


@pytest.fixture(scope="module")
def apartments() -> list[GeneratedApartment]:
    """A batch of apartments over the default settings, without the robot's door check, for speed."""

    return [generate_apartment(SETTINGS, seed) for seed in SEEDS]


def test_same_seed_and_settings_give_the_same_apartment():
    first, second = generate_apartment(SETTINGS, 7), generate_apartment(SETTINGS, 7)

    assert layout_to_dict(first.layout) == layout_to_dict(second.layout)
    assert layout_to_dict(generate_apartment(SETTINGS, 8).layout) != layout_to_dict(first.layout)


def test_every_layout_is_valid(apartments):
    for apartment in apartments:
        check_layout(apartment.layout)


def test_the_layout_lists_every_room_with_its_kind_and_parts(apartments):
    for apartment in apartments:
        listed = {room.id: (room.kind, room.parts) for room in apartment.layout.rooms}
        placed = {room.name: (room.kind, [(p.x0, p.y0, p.x1, p.y1) for p in room.parts]) for room in apartment.rooms}
        assert listed == placed


def test_every_room_keeps_to_the_size_limits(apartments):
    for apartment in apartments:
        for room in apartment.rooms:
            if room.kind == "hallway":
                assert all(part.short_side >= SETTINGS.hallway_width[0] - 1e-6 for part in room.parts)
            else:
                assert all(part.short_side >= SETTINGS.min_small_room_width - 1e-6 for part in room.parts)
                assert room.main.short_side >= min_width(room.kind, SETTINGS) - 1e-6
                assert room.main.aspect <= SETTINGS.max_aspect + 1e-6


def test_every_room_is_reached_from_the_front_door_without_walking_through_a_private_room(apartments):
    for apartment in apartments:
        links = door_links(apartment)
        front = [rooms[0] for rooms in links if rooms[1] is None]
        assert front, f"seed {apartment.seed} has no outside door"

        # Walk from the front door's room, never onward out of a private room.
        private = {room.name for room in apartment.rooms if room.private}
        reached, frontier = set(), [front[0]]
        while frontier:
            name = frontier.pop()
            if name in reached:
                continue
            reached.add(name)
            if name not in private:
                frontier += [b if a == name else a for a, b in links if name in (a, b) and b]
        assert reached == {room.name for room in apartment.rooms}, f"seed {apartment.seed}"
        assert all(sum(name in pair for pair in links) == 1 for name in private), f"seed {apartment.seed}"


def door_links(apartment: GeneratedApartment) -> list[tuple[str, str | None]]:
    """Return the rooms on both sides of every door, or the room and None for a door to the outside."""

    links = []
    for opening in apartment.layout.openings:
        if opening.type == "door":
            x, y = opening_middle(apartment.layout, opening)
            beside = [room.name for room in apartment.rooms if near_room(room, x, y)]
            links.append((beside[0], beside[1] if len(beside) > 1 else None))

    return links


def opening_middle(layout: Layout, opening: Opening) -> tuple[float, float]:
    """Return the middle of a door or window, on its wall's center line."""

    wall = next(wall for wall in layout.walls if wall.id == opening.wall)
    start, end = layout.wall_ends(wall)
    share = (opening.offset + opening.width / 2) / layout.wall_length(wall)

    return start.x + (end.x - start.x) * share, start.y + (end.y - start.y) * share


def near_room(room: PlacedRoom, x: float, y: float) -> bool:
    """Tell whether a point lies in a room or on its edge."""

    return any(part.x0 - 1e-6 <= x <= part.x1 + 1e-6 and part.y0 - 1e-6 <= y <= part.y1 + 1e-6 for part in room.parts)


def room_at(apartment: GeneratedApartment, point: tuple[float, float]) -> str | None:
    """Return the name of the room a point lies inside, or None outside the apartment."""

    rooms = [room.name for room in apartment.rooms if any(part.contains(point) for part in room.parts)]

    return rooms[0] if rooms else None


def test_windows_sit_in_outer_walls_and_every_room_that_needs_daylight_has_one(apartments):
    for apartment in apartments:
        layout = apartment.layout
        walls = {wall.id: wall for wall in layout.walls}
        windows = [opening for opening in layout.openings if opening.type == "window"]
        assert all(walls[window.wall].thickness == SETTINGS.outer_thickness for window in windows)

        for room in apartment.rooms:
            if room.needs_daylight:
                assert any(near_room(room, *opening_middle(layout, window)) for window in windows), (
                    f"seed {apartment.seed}: {room.name} has no window"
                )


def test_the_batch_varies_within_the_settings(apartments):
    assert any(apartment.l_shape for apartment in apartments)
    assert any(not apartment.l_shape for apartment in apartments)
    assert {apartment.window_sides for apartment in apartments} == {1, 2, 3, 4}

    for apartment in apartments:
        kinds = [room.kind for room in apartment.rooms]
        assert SETTINGS.bedrooms[0] <= kinds.count("bedroom") <= SETTINGS.bedrooms[1]
        assert SETTINGS.bathrooms[0] <= kinds.count("bathroom") <= SETTINGS.bathrooms[1]


def test_rooms_do_not_overlap(apartments):
    for apartment in apartments:
        parts = [part for room in apartment.rooms for part in room.parts]
        for number, first in enumerate(parts):
            for second in parts[number + 1 :]:
                overlap_x = min(first.x1, second.x1) - max(first.x0, second.x0)
                overlap_y = min(first.y1, second.y1) - max(first.y0, second.y0)
                assert min(overlap_x, overlap_y) < 1e-6, f"seed {apartment.seed}"


def test_some_rooms_are_shaped_like_an_l(apartments):
    corner_rooms = [room for apartment in apartments for room in apartment.rooms if len(room.parts) > 1]

    assert corner_rooms
    assert all(len(room.parts) == 2 and forms_l(*room.parts) for room in corner_rooms)


def test_an_l_wraps_around_a_room_that_opens_onto_the_hallway(apartments):
    for apartment in apartments:
        hallway = next((room for room in apartment.rooms if room.kind == "hallway"), None)
        links = {frozenset(link) for link in door_links(apartment)}
        for room in apartment.rooms:
            others = [other for other in apartment.rooms if other is not room]
            wrapped = wrapped_room(room, others) if len(room.parts) > 1 else None
            if hallway is None or wrapped is None or wrapped is hallway or room is hallway:
                continue
            shared = rooms_shared_stretch(hallway.parts, wrapped.parts)
            assert shared and shared.length >= shortest_door_wall(SETTINGS) - 1e-6, f"seed {apartment.seed}"
            assert frozenset((wrapped.name, hallway.name)) in links, f"seed {apartment.seed}: {wrapped.name}"


def test_no_stretch_of_hallway_runs_on_past_its_last_door(apartments):
    for apartment in apartments:
        hallway = next((room for room in apartment.rooms if room.kind == "hallway"), None)
        if hallway is None or len(hallway.parts) > 1:
            continue
        rect = hallway.parts[0]
        axis = 0 if rect.width >= rect.depth else 1
        low, high = (rect.x0, rect.x1) if axis == 0 else (rect.y0, rect.y1)
        door_ends = [
            point[axis]
            for opening in apartment.layout.openings
            if opening.type == "door"
            for point in opening_ends(apartment.layout, opening)
            if near_room(hallway, *point)
        ]
        assert door_ends, f"seed {apartment.seed}"
        assert min(door_ends) - low < 0.6 and high - max(door_ends) < 0.6, f"seed {apartment.seed}"


def opening_ends(layout: Layout, opening: Opening) -> list[tuple[float, float]]:
    """Return the two ends of a door or window, on its wall's center line."""

    wall = next(wall for wall in layout.walls if wall.id == opening.wall)
    start, end = layout.wall_ends(wall)
    length = layout.wall_length(wall)

    return [
        (start.x + (end.x - start.x) * distance / length, start.y + (end.y - start.y) * distance / length)
        for distance in (opening.offset, opening.offset + opening.width)
    ]


def test_rooms_that_jut_in_from_the_hallway_are_rectangles_with_a_door_onto_it(apartments):
    end_rooms = 0
    for apartment in apartments:
        hallway = next((room for room in apartment.rooms if room.kind == "hallway"), None)
        links = {frozenset(link) for link in door_links(apartment)}
        for room in apartment.rooms:
            if room.opens_to_hallway:
                assert len(room.parts) == 1, f"seed {apartment.seed}: {room.name}"
                assert frozenset((room.name, hallway.name)) in links, f"seed {apartment.seed}: {room.name}"
                end_rooms += reaches_across(room.parts[0], hallway)

    assert end_rooms, "no room took in a hallway's end"


def reaches_across(part: Rect, hallway: PlacedRoom) -> bool:
    """Tell whether a room's rectangle spans the hallway's whole width at one of its ends."""

    hall = hallway.parts[0]
    if hall.width >= hall.depth:
        return part.y0 <= hall.y0 + 1e-6 and part.y1 >= hall.y1 - 1e-6
    return part.x0 <= hall.x0 + 1e-6 and part.x1 >= hall.x1 - 1e-6


def test_walls_on_the_outline_are_thick_and_no_wall_runs_inside_a_room(apartments):
    for apartment in apartments:
        layout = apartment.layout
        for wall in layout.walls:
            # Look a little to either side of the wall, off its middle, where the rectangles of an L may meet.
            start, end = layout.wall_ends(wall)
            middle = (start.x + (end.x - start.x) * 0.37, start.y + (end.y - start.y) * 0.37)
            step = (0.0, 0.05) if start.y == end.y else (0.05, 0.0)
            sides = [room_at(apartment, (middle[0] + step[0] * sign, middle[1] + step[1] * sign)) for sign in (-1, 1)]

            assert sides[0] != sides[1], f"seed {apartment.seed}: wall {wall.id} runs inside {sides[0]}"
            outside = None in sides
            expected = SETTINGS.outer_thickness if outside else SETTINGS.inner_thickness
            assert wall.thickness == expected, f"seed {apartment.seed}: wall {wall.id}"


def test_the_outline_of_an_l_includes_the_step():
    # The west side comes in two stretches, one per block.
    sides = outline_sides([Rect(0, 0, 8, 4), Rect(0, 4, 5, 10)])

    lengths = sorted(round(side.length, 6) for side in sides)
    assert lengths == [3, 4, 4, 5, 6, 6, 8]


@pytest.mark.parametrize("seed", range(10))
def test_apartments_built_with_the_robot_check_compile_and_every_door_passes(seed):
    apartment = generate_apartment(SETTINGS, seed, robot_door_check)
    model = build_scene(apartment.layout, PrefabCatalog(PrefabLibrary([]))).spec.compile()
    assert isinstance(model, mujoco.MjModel)

    # Ask the check again about every door, from the rooms on both its sides.
    centers = {room.name: room.main.center for room in apartment.rooms}
    doors = [opening for opening in apartment.layout.openings if opening.type == "door"]
    links = dict(zip((door.id for door in doors), door_links(apartment)))
    spots = {door_id: [centers[name] for name in rooms if name] for door_id, rooms in links.items()}
    assert robot_door_check(apartment.layout, spots) == set(spots)


def two_rooms(door: Opening, split: float = 3.0) -> Layout:
    """Two rooms, 6 m wide, one above the other in a 6 m deep outline, with a door in the wall between them at y =
    split."""

    nodes = {
        name: Node(name, x, y)
        for name, x, y in [("a", 0, 0), ("b", 6, 0), ("c", 0, split), ("d", 6, split), ("e", 0, 6), ("f", 6, 6)]
    }
    walls = [
        Wall("w1", "a", "b", 0.25, 2.5),
        Wall("w2", "a", "c", 0.25, 2.5),
        Wall("w3", "b", "d", 0.25, 2.5),
        Wall("w4", "c", "d", 0.1, 2.5),
        Wall("w5", "c", "e", 0.25, 2.5),
        Wall("w6", "d", "f", 0.25, 2.5),
        Wall("w7", "e", "f", 0.25, 2.5),
    ]

    return Layout(nodes, walls, [door], [], [], 0)


# A door in the middle of the wall between the rooms, opening into the upper room, so it's pushed from below.
DOOR = Opening("door1", "door", "w4", 2.5, 0.9, 2.1, 0.0, "left_handed", "left")


def test_a_door_in_an_open_wall_passes():
    layout = two_rooms(DOOR)

    assert robot_door_check(layout, {"door1": [(3.0, 1.5), (3.0, 4.5)]}) == {"door1"}


def test_a_door_without_room_to_park_in_front_of_it_fails():
    # The lower room is deep enough to stand in, but too shallow for the straight run up to the door.
    layout = two_rooms(DOOR, split=1.0)

    assert robot_door_check(layout, {"door1": [(3.0, 0.5), (3.0, 3.5)]}) == set()


def test_a_door_without_room_beyond_it_to_drive_on_fails():
    # Pushed into a shallow upper room, the robot can't drive on past the leaf it pushed open.
    layout = two_rooms(DOOR, split=5.0)

    assert robot_door_check(layout, {"door1": [(3.0, 2.5), (3.0, 5.5)]}) == set()
    assert robot_door_check(layout, {"door1": [(3.0, 2.5)]}) == {"door1"}
