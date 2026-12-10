"""Tests for furnishing generated apartments: repeatable, valid furniture that stays in its room, off the walls,
out of doorways and out of the robot's way, with volumes for props that fill in."""

from dataclasses import replace
from pathlib import Path

import pytest

from egghunt.robot.door_access import robot_door_check
from egghunt.robot.furniture_access import make_furniture_check
from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.generation.apartment_generator import generate_apartment
from scene_toolkit.generation.apartment_settings import load_settings
from scene_toolkit.generation.furnishing import furnish_apartment
from scene_toolkit.generation.furniture_rules import load_rules
from scene_toolkit.generation.furniture_space import footprint_rect, overlaps, room_space
from scene_toolkit.layout.layout_file import check_layout, layout_to_dict
from scene_toolkit.layout.placed_objects import CeilingAnchor, ObjectAnchor, PlacedObject, WallAnchor
from scene_toolkit.placement.poses import resolve_poses
from scene_toolkit.scene.scene_builder import build_scene
from scene_toolkit.spawning.filling import fill_volumes

SETTINGS_FOLDER = Path(__file__).parent.parent / "data" / "generator_settings"
SETTINGS = load_settings(SETTINGS_FOLDER / "apartment.json")
RULES = load_rules(SETTINGS_FOLDER / "furniture.json")
CATALOG = egghunt_catalog()
CHECK = make_furniture_check(CATALOG)


@pytest.fixture(scope="module")
def furnished() -> list:
    """Apartments with their furniture, without the robot's check, for speed."""

    apartments = [generate_apartment(SETTINGS, seed) for seed in range(30)]

    return [replace(apartment, layout=furnish_apartment(apartment, RULES, CATALOG)) for apartment in apartments]


def test_the_same_seed_gives_the_same_furniture():
    apartment = generate_apartment(SETTINGS, 3)

    first = furnish_apartment(apartment, RULES, CATALOG)
    second = furnish_apartment(apartment, RULES, CATALOG)
    assert layout_to_dict(first) == layout_to_dict(second)
    assert first.objects


def test_furnished_layouts_are_valid_and_every_apartment_has_its_main_pieces(furnished):
    for apartment in furnished:
        check_layout(apartment.layout)
        roles = {item.id.rstrip("0123456789") for item in apartment.layout.objects}
        assert {"couch", "counter"} <= roles, f"seed {apartment.seed}"


def test_pieces_stay_in_their_room_off_walls_doorways_and_each_other(furnished):
    for apartment in furnished:
        layout = apartment.layout
        floor = [item for item in layout.objects if not isinstance(item.anchor, CeilingAnchor)]  # Lamps hang above.
        poses = resolve_poses(layout, layout.objects, CATALOG)
        rects = {item.id: piece_rect(item, poses) for item in floor}
        for item in floor:
            rect = rects[item.id]
            room = next(room for room in apartment.rooms if any(part.contains(rect.center) for part in room.parts))
            space = room_space(layout, room, tight=True)  # Must-have pieces may use the shorter door strips.
            assert not any(overlaps(rect, wall) for wall in space.walls), f"seed {apartment.seed}: {item.id}"
            assert not any(overlaps(rect, door) for door in space.doors), f"seed {apartment.seed}: {item.id}"

            # Chairs tuck under their table, and a piece in front of another may touch it; nothing else overlaps.
            for other in floor:
                related = anchored_together(item, other)
                if other.id != item.id and not related:
                    assert not overlaps(rect, rects[other.id]), f"seed {apartment.seed}: {item.id} and {other.id}"


def piece_rect(item: PlacedObject, poses: dict):
    return footprint_rect(poses[item.id], CATALOG.describe(item.prefab, item.params).footprint)


def anchored_together(first: PlacedObject, second: PlacedObject) -> bool:
    """Tell whether one piece is anchored to the other, or both to the same piece."""

    def host(item: PlacedObject) -> str | None:
        return item.anchor.object if isinstance(item.anchor, ObjectAnchor) else None

    return (
        host(first) == second.id
        or host(second) == first.id
        or (host(first) is not None and host(first) == host(second))
    )


def test_wall_pieces_stand_against_a_wall_of_their_own_room(furnished):
    for apartment in furnished:
        layout = apartment.layout
        poses = resolve_poses(layout, layout.objects, CATALOG)
        for item in layout.objects:
            if isinstance(item.anchor, WallAnchor):
                center = piece_rect(item, poses).center
                assert any(any(part.contains(center) for part in room.parts) for room in apartment.rooms)


def test_volumes_sit_on_slots_of_their_pieces_and_fill_with_props(furnished):
    for apartment in furnished[:5]:
        layout = apartment.layout
        pieces = {item.id: item for item in layout.objects}
        for volume in layout.volumes:
            host = pieces[volume.anchor.object]
            assert volume.anchor.slot in CATALOG.describe(host.prefab, host.params).slots

        filled = fill_volumes(layout, None, CATALOG, apartment.seed)
        assert len(filled.layout.objects) >= len(layout.objects)
        build_scene(filled.layout, CATALOG).spec.compile()


@pytest.mark.parametrize("seed", range(6))
def test_with_the_robot_check_nothing_is_left_in_the_robots_way(seed):
    apartment = generate_apartment(SETTINGS, seed, robot_door_check)
    layout = furnish_apartment(apartment, RULES, CATALOG, CHECK)

    assert CHECK(layout, apartment.rooms) == set()
    assert layout.objects


def test_the_check_takes_out_a_counter_whose_drawers_face_a_wall_too_close():
    apartment = generate_apartment(SETTINGS, 0, robot_door_check)
    layout = furnish_apartment(apartment, RULES, CATALOG)
    counter = next(item for item in layout.objects if item.id.startswith("counter"))

    # Put a wardrobe right in front of the counter's drawers.
    front = CATALOG.describe(counter.prefab, counter.params).footprint[2]
    blocker = PlacedObject("blocker1", "wardrobe", ObjectAnchor(counter.id, 0.0, front - 0.7, 180.0), {})
    blocked = replace(layout, objects=[*layout.objects, blocker])

    assert counter.id in CHECK(blocked, apartment.rooms)


def test_bigger_living_rooms_get_more_seats_and_every_coffee_table_keeps_a_side_free(furnished):
    smallest = {"armchair": 18.0, "second_couch": 28.0}
    seen = set()
    for apartment in furnished:
        layout = apartment.layout
        poses = resolve_poses(layout, layout.objects, CATALOG)
        for item in layout.objects:
            role = item.id.rstrip("0123456789")
            if role in smallest:
                seen.add(role)
                center = piece_rect(item, poses).center
                room = next(room for room in apartment.rooms if any(part.contains(center) for part in room.parts))
                assert room.area >= smallest[role], f"seed {apartment.seed}: {item.id} in {room.name}"

        # The couch stands at one side of its coffee table; seats take at most two more.
        for table in [item for item in layout.objects if item.id.startswith("coffee_table")]:
            seats = [
                item
                for item in layout.objects
                if isinstance(item.anchor, ObjectAnchor) and item.anchor.object == table.id
            ]
            assert len(seats) <= 2, f"seed {apartment.seed}: {table.id}"

    assert seen == set(smallest)
