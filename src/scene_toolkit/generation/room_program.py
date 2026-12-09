"""Decides which rooms an apartment gets, before any of them is placed.

The rooms fall in two zones. The day zone holds the living room, the kitchen and the dining room,
or one open-plan room for all three. The night zone holds the bedrooms and bathrooms, which are private:
nobody walks through them to reach another room. A hallway joins the night zone's rooms to the day zone
when there is more than one of them. Floor the night zone's rooms don't fill becomes storage.
Bedrooms and bathrooms get an area to aim for; the day zone gets the floor that's left (see floor_plan.py).
"""

import random
from dataclasses import dataclass

from scene_toolkit.generation.apartment_settings import ApartmentSettings, draw, draw_count
from scene_toolkit.generation.plan_geometry import Rect
from scene_toolkit.scene.doors import CASING_WIDTH

DAYLIGHT_KINDS = {"living", "kitchen", "dining", "bedroom"}  # Rooms that need a window.
PRIVATE_KINDS = {"bedroom", "bathroom", "storage"}  # Rooms nobody walks through.
SMALL_KINDS = {"kitchen", "bathroom", "storage"}  # Rooms that may be narrower than the others.

# Shares of the day zone's floor for each of its rooms, when they're separate.
DAY_SHARES = {"living": 0.5, "kitchen": 0.25, "dining": 0.25}


@dataclass(frozen=True)
class RoomSpec:
    """One room to place: its kind, its name in the plan, and the floor area it aims for."""

    name: str
    kind: str
    area: float  # Square meters; zero for day-zone rooms, which share whatever the night zone leaves.

    @property
    def needs_daylight(self) -> bool:
        return self.kind in DAYLIGHT_KINDS

    @property
    def private(self) -> bool:
        return self.kind in PRIVATE_KINDS


@dataclass(frozen=True)
class RoomProgram:
    """The rooms an apartment gets, by zone."""

    day: list[RoomSpec]
    night: list[RoomSpec]
    open_plan: bool

    @property
    def needs_hallway(self) -> bool:
        return len(self.night) > 1


@dataclass(frozen=True)
class PlacedRoom:
    """A room laid out on the plan, as one rectangle on the walls' center lines, or two touching ones for a room
    shaped like an L (see corner_rooms.py)."""

    name: str
    kind: str
    parts: tuple[Rect, ...]
    opens_to_hallway: bool = False  # A day room that juts in from the hallway side gets a door onto it too.

    @property
    def main(self) -> Rect:
        """The room's largest rectangle, where its label and the robot's spot in it go."""

        return max(self.parts, key=lambda part: part.area)

    @property
    def area(self) -> float:
        return sum(part.area for part in self.parts)

    @property
    def needs_daylight(self) -> bool:
        return self.kind in DAYLIGHT_KINDS

    @property
    def private(self) -> bool:
        return self.kind in PRIVATE_KINDS


def make_program(rng: random.Random, settings: ApartmentSettings) -> RoomProgram:
    """Draw the rooms for one apartment: open plan or not, and how many bedrooms and bathrooms."""

    open_plan = rng.random() < settings.open_plan_chance
    if open_plan:
        day = [RoomSpec("living_kitchen", "living", 0.0)]
    else:
        day = [
            RoomSpec("living", "living", 0.0),
            RoomSpec("kitchen", "kitchen", 0.0),
            RoomSpec("dining", "dining", 0.0),
        ]

    # The first bedroom is the main one, a bit bigger than the rest.
    night = []
    for number in range(draw_count(rng, settings.bedrooms)):
        size = settings.room_areas["main_bedroom" if number == 0 else "bedroom"]
        night.append(RoomSpec(f"bedroom{number + 1}", "bedroom", draw(rng, size, 0.5)))
    for number in range(draw_count(rng, settings.bathrooms)):
        night.append(RoomSpec(f"bathroom{number + 1}", "bathroom", draw(rng, settings.room_areas["bathroom"], 0.5)))

    return RoomProgram(day, night, open_plan)


def min_width(kind: str, settings: ApartmentSettings) -> float:
    """Return the narrowest a room of a kind may be."""

    return settings.min_small_room_width if kind in SMALL_KINDS else settings.min_room_width


def shortest_door_wall(settings: ApartmentSettings) -> float:
    """Return the shortest stretch of inner wall the narrowest door fits in, clear of the walls at both ends."""

    return settings.door_width[0] + 2 * (settings.inner_thickness / 2 + CASING_WIDTH + settings.door_corner_gap)
