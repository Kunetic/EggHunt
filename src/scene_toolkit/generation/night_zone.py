"""Lays out the night zone: the bedrooms, the bathrooms and the hallway that joins them to the day zone.

The night zone is a rectangle that touches the day zone along its bottom side. Everything here is placed in
the zone's own frame: x runs from 0 to the zone's width, y from 0 at the day zone up to the zone's depth,
so its left side faces west, its right side east and its far end north. There are two ways to lay it out:
- columns: a hallway runs up the zone, with a column of rooms on one or both sides of it;
- a row: a hallway runs across the zone along the day zone, with a row of rooms beyond it.
Rooms that need daylight go to the sides with windows. Floor the rooms don't fill becomes a storage room.
All lengths are in meters.
"""

import random

from scene_toolkit.generation.apartment_settings import ApartmentSettings, draw
from scene_toolkit.generation.plan_geometry import EAST, WEST, Point, Rect
from scene_toolkit.generation.room_program import PlacedRoom, RoomSpec, min_width

Column = tuple[str, float, bool]  # Its side of the hallway ("west" or "east"), its width, and whether it's lit.
Stacked = tuple[str, str, float, float]  # A room's name and kind, and where it starts and ends along its column.
MOST_GROWTH = 1.3  # How many times its own length a room may grow to fill a column; more becomes storage.


def place_night_zone(
    rng: random.Random,
    specs: list[RoomSpec],
    width: float,
    depth: float | None,
    window_sides: set[Point],
    settings: ApartmentSettings,
) -> list[PlacedRoom] | None:
    """Lay out the night zone's rooms in its own frame, or return None when they don't fit.

    The depth is fixed for the wing of an L-shape; otherwise the rooms decide it.
    """

    if len(specs) == 1:
        return place_single_room(specs[0], width, depth, settings)

    layouts = [place_in_columns, place_in_row]
    rng.shuffle(layouts)
    for place in layouts:
        rooms = place(rng, specs, width, depth, window_sides, settings)
        if rooms:
            return rooms

    return None


def place_single_room(
    spec: RoomSpec, width: float, depth: float | None, settings: ApartmentSettings
) -> list[PlacedRoom] | None:
    """Give the whole zone to its only room, which opens onto the day zone."""

    depth = depth or round(max(spec.area / width, min_width(spec.kind, settings)), 2)
    if min(width, depth) < min_width(spec.kind, settings):
        return None

    return [PlacedRoom(spec.name, spec.kind, (Rect(0.0, 0.0, width, depth),))]


def place_in_columns(
    rng: random.Random,
    specs: list[RoomSpec],
    width: float,
    depth: float | None,
    window_sides: set[Point],
    settings: ApartmentSettings,
) -> list[PlacedRoom] | None:
    """Run the hallway up the zone, with the rooms in a column on one or both sides of it."""

    # Pick the hallway's place: between two columns when the zone is wide enough, else along one side.
    hallway_width = draw(rng, settings.hallway_width)
    columns = choose_columns(rng, width - hallway_width, window_sides, settings)
    if columns is None:
        return None
    assigned = assign_to_columns(specs, columns)
    if any(not column_specs for column_specs in assigned):
        return None

    # Each room gets the length that gives it its area; the longest column sets the zone's depth.
    lengths = [
        [room_length(spec, column[1], settings) for spec in column_specs]
        for column, column_specs in zip(columns, assigned)
    ]
    depth = depth or round(max(sum(column_lengths) for column_lengths in lengths), 2)

    # Stack each column's rooms up the zone, beside the hallway.
    west_width = columns[0][1] if columns[0][0] == "west" else 0.0
    rooms = [PlacedRoom("hallway", "hallway", (Rect(west_width, 0.0, west_width + hallway_width, depth),))]
    for (side, column_width, _), column_specs, column_lengths in zip(columns, assigned, lengths):
        stacked = stack_rooms(rng, column_specs, column_lengths, column_width, depth, settings)
        if stacked is None:
            return None
        x = 0.0 if side == "west" else west_width + hallway_width
        rooms += [PlacedRoom(name, kind, (Rect(x, low, x + column_width, high),)) for name, kind, low, high in stacked]

    return rooms


def choose_columns(
    rng: random.Random, room_width: float, window_sides: set[Point], settings: ApartmentSettings
) -> list[Column] | None:
    """Split the width beside the hallway into one or two columns of rooms, or return None when it can't."""

    smallest = settings.min_small_room_width
    west_lit, east_lit = WEST in window_sides, EAST in window_sides
    if room_width < smallest:
        return None

    if room_width >= 2 * smallest and rng.random() < 0.7:
        # A column without windows only holds bathrooms and storage, so it stays narrow.
        if west_lit == east_lit:
            west = round(room_width / 2 + draw(rng, (-0.4, 0.4)), 2)
        else:
            narrow = min(draw(rng, (smallest, smallest + 0.6)), room_width - settings.min_room_width)
            west = narrow if east_lit else round(room_width - narrow, 2)
        if min(west, room_width - west) < smallest:
            return None
        return [("west", west, west_lit), ("east", round(room_width - west, 2), east_lit)]

    # One column, on a side with windows when only one has them.
    on_west = west_lit if west_lit != east_lit else rng.random() < 0.5

    return [("west", room_width, west_lit)] if on_west else [("east", room_width, east_lit)]


def assign_to_columns(specs: list[RoomSpec], columns: list[Column]) -> list[list[RoomSpec]]:
    """Share the rooms out over the columns: rooms that need daylight to lit columns, the rest to unlit ones,
    each to the column that's shortest so far."""

    assigned = [[] for _ in columns]
    filled = [0.0] * len(columns)
    for spec in sorted(specs, key=lambda spec: (not spec.needs_daylight, -spec.area)):
        fitting = [index for index, (_, width, lit) in enumerate(columns) if lit == spec.needs_daylight]
        index = min(fitting or range(len(columns)), key=lambda index: filled[index])
        assigned[index].append(spec)
        filled[index] += spec.area / columns[index][1]

    return assigned


def room_length(spec: RoomSpec, width: float, settings: ApartmentSettings) -> float:
    """Return how long a room of a given width should be to get its area, within its size limits."""

    return min(max(spec.area / width, min_width(spec.kind, settings)), settings.max_aspect * width)


def stack_rooms(
    rng: random.Random,
    specs: list[RoomSpec],
    lengths: list[float],
    width: float,
    total: float,
    settings: ApartmentSettings,
) -> list[Stacked] | None:
    """Fit rooms one after another into a total length, in a random order, or return None when they can't.

    Rooms shrink toward their smallest or grow toward their longest to fit; floor that's still left becomes storage.
    """

    smallest = [max(min_width(spec.kind, settings), width / settings.max_aspect) for spec in specs]
    longest = [
        max(low, min(settings.max_aspect * width, length * MOST_GROWTH)) for low, length in zip(smallest, lengths)
    ]
    fitted = fit_lengths(lengths, smallest, longest, total)
    if fitted is None:
        return None
    sizes, left_over = fitted

    # Floor left over becomes a storage room, when it's big enough to be one.
    pieces = [(spec.name, spec.kind, size) for spec, size in zip(specs, sizes)]
    if left_over > 0:
        if not min_width("storage", settings) <= left_over <= settings.max_aspect * width:
            return None
        pieces.append((f"storage_{specs[0].name}", "storage", left_over))
    rng.shuffle(pieces)

    # Place them end to end, rounded to the centimeter, the last one ending exactly at the total.
    stacked, start = [], 0.0
    for number, (name, kind, size) in enumerate(pieces):
        end = total if number == len(pieces) - 1 else round(start + size, 2)
        stacked.append((name, kind, start, end))
        start = end

    return stacked


def fit_lengths(
    lengths: list[float], smallest: list[float], longest: list[float], total: float
) -> tuple[list[float], float] | None:
    """Scale lengths to add up to a total, keeping each within its limits, and say how much is left over.

    Returns None when even the smallest lengths add up to more than the total.
    """

    if sum(smallest) > total + 1e-6:
        return None

    # Too long: shrink every length the same share of the way to its smallest.
    if sum(lengths) > total:
        share = (sum(lengths) - total) / (sum(lengths) - sum(smallest))
        return [length - (length - low) * share for length, low in zip(lengths, smallest)], 0.0

    # Too short: grow every length the same share of the way to its longest, and keep what's left.
    room_to_grow = sum(high - length for length, high in zip(lengths, longest))
    share = min(1.0, (total - sum(lengths)) / room_to_grow) if room_to_grow > 0 else 1.0
    grown = [length + (high - length) * share for length, high in zip(lengths, longest)]

    return grown, max(0.0, total - sum(grown))


def place_in_row(
    rng: random.Random,
    specs: list[RoomSpec],
    width: float,
    depth: float | None,
    window_sides: set[Point],
    settings: ApartmentSettings,
) -> list[PlacedRoom] | None:
    """Run the hallway across the zone along the day zone, with all the rooms in a row beyond it."""

    # The row's depth gives the rooms their areas over the zone's width, unless the wing fixes it.
    hallway_width = draw(rng, settings.hallway_width)
    deepest_minimum = max(min_width(spec.kind, settings) for spec in specs)
    row_depth = (
        depth - hallway_width if depth else round(max(sum(spec.area for spec in specs) / width, deepest_minimum), 2)
    )
    if row_depth < deepest_minimum:
        return None

    # Rooms sit side by side along x; each is as wide as its area needs, within its size limits.
    lengths = [room_length(spec, row_depth, settings) for spec in specs]
    stacked = stack_rooms(rng, specs, lengths, row_depth, width, settings)
    if stacked is None:
        return None

    top = hallway_width + row_depth
    rooms = [PlacedRoom("hallway", "hallway", (Rect(0.0, 0.0, width, hallway_width),))]

    return rooms + [PlacedRoom(name, kind, (Rect(low, hallway_width, high, top),)) for name, kind, low, high in stacked]
