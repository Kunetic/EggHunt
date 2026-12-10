"""Hangs lights from the ceiling in every room of a generated apartment.

Each rectangle of a room gets one light for every so many square meters of floor, at least one, spread evenly
along its longer side, down the middle of its shorter side. The lights are objects of the rule's prefab, anchored
to the ceiling, like any other object in the layout.
"""

from dataclasses import dataclass, field, replace

from scene_toolkit.generation.plan_geometry import Point, Rect
from scene_toolkit.generation.room_program import PlacedRoom
from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.layout.placed_objects import CeilingAnchor, PlacedObject


@dataclass(frozen=True)
class LightRule:
    """Which prefab lights the rooms, with what settings, and how many square meters of floor each one lights."""

    prefab: str
    area_per_light: float
    params: dict = field(default_factory=dict)


def hang_room_lights(layout: Layout, rooms: list[PlacedRoom], rule: LightRule) -> Layout:
    """Return the layout with lights hung in every room."""

    objects = list(layout.objects)
    used = {item.id for item in objects}
    number = 0
    for room in rooms:
        for part in room.parts:
            for x, y in light_spots(part, rule.area_per_light):
                number += 1
                while f"lamp{number}" in used:
                    number += 1
                objects.append(PlacedObject(f"lamp{number}", rule.prefab, CeilingAnchor(x, y, 0.0), dict(rule.params)))

    return replace(layout, objects=objects)


def light_spots(part: Rect, area_per_light: float) -> list[Point]:
    """Return where a rectangle's lights go: evenly along its longer side, down the middle of the shorter one."""

    count = max(1, round(part.area / area_per_light))
    middle_x, middle_y = part.center
    if part.width >= part.depth:
        return [(round(part.x0 + (index + 0.5) * part.width / count, 3), middle_y) for index in range(count)]

    return [(middle_x, round(part.y0 + (index + 0.5) * part.depth / count, 3)) for index in range(count)]
