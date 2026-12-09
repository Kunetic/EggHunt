"""Lays out the day zone: one open-plan room, or a living room, a kitchen and a dining room.

The day zone is a rectangle along the outline's south side. Its rooms are cut from it with straight cuts,
in one of a few arrangements, each a set of shares of the zone:
- the living room in a column on one side, with the kitchen and the dining room stacked in the other;
- three strips, one above the other, each across the zone's whole width;
- the living room across the zone, with the kitchen and the dining room side by side above or below it.
The floor plan (see floor_plan.py) tries the arrangements in a random order and keeps the first that works.
All lengths are in meters.
"""

import random

from scene_toolkit.generation.plan_geometry import Rect
from scene_toolkit.generation.room_program import DAY_SHARES, PlacedRoom, RoomSpec


def day_zone_options(rng: random.Random, specs: list[RoomSpec], zone: Rect) -> list[list[PlacedRoom]]:
    """Return the day zone's possible arrangements, in a random order."""

    if len(specs) == 1:
        return [[PlacedRoom(specs[0].name, specs[0].kind, (zone,))]]

    # Every room's share of the zone wobbles a little around its usual one.
    shares = {spec.name: DAY_SHARES[spec.kind] + rng.uniform(-0.06, 0.06) for spec in specs}
    total = sum(shares.values())
    shares = {name: share / total for name, share in shares.items()}
    kinds = {spec.name: spec.kind for spec in specs}
    others = [name for name in shares if name != "living"]
    rng.shuffle(others)

    options = []
    for flipped in (False, True):
        options.append(living_beside(zone, shares, others, flipped))
        options.append(living_across(zone, shares, others, flipped))
    order = ["living", *others]
    rng.shuffle(order)
    options.append(strips(zone, shares, order))
    rng.shuffle(options)

    return [[PlacedRoom(name, kinds[name], (rect,)) for name, rect in option] for option in options]


def living_beside(zone: Rect, shares: dict[str, float], others: list[str], on_east: bool) -> list[tuple[str, Rect]]:
    """Put the living room in a column on one side, and the other two rooms stacked in the other column."""

    cut = snap(zone.x0 + zone.width * (1 - shares["living"] if on_east else shares["living"]))
    living = Rect(cut, zone.y0, zone.x1, zone.y1) if on_east else Rect(zone.x0, zone.y0, cut, zone.y1)
    rest = Rect(zone.x0, zone.y0, cut, zone.y1) if on_east else Rect(cut, zone.y0, zone.x1, zone.y1)
    middle = snap(rest.y0 + rest.depth * shares[others[0]] / (shares[others[0]] + shares[others[1]]))

    return [
        ("living", living),
        (others[0], Rect(rest.x0, rest.y0, rest.x1, middle)),
        (others[1], Rect(rest.x0, middle, rest.x1, rest.y1)),
    ]


def living_across(zone: Rect, shares: dict[str, float], others: list[str], on_top: bool) -> list[tuple[str, Rect]]:
    """Put the living room across the zone, and the other two rooms side by side above or below it."""

    cut = snap(zone.y0 + zone.depth * (1 - shares["living"] if on_top else shares["living"]))
    living = Rect(zone.x0, cut, zone.x1, zone.y1) if on_top else Rect(zone.x0, zone.y0, zone.x1, cut)
    rest = Rect(zone.x0, zone.y0, zone.x1, cut) if on_top else Rect(zone.x0, cut, zone.x1, zone.y1)
    middle = snap(rest.x0 + rest.width * shares[others[0]] / (shares[others[0]] + shares[others[1]]))

    return [
        ("living", living),
        (others[0], Rect(rest.x0, rest.y0, middle, rest.y1)),
        (others[1], Rect(middle, rest.y0, rest.x1, rest.y1)),
    ]


def strips(zone: Rect, shares: dict[str, float], order: list[str]) -> list[tuple[str, Rect]]:
    """Cut the zone into strips across its whole width, one above the other, in the given order."""

    rooms, start = [], zone.y0
    for number, name in enumerate(order):
        end = zone.y1 if number == len(order) - 1 else snap(start + zone.depth * shares[name])
        rooms.append((name, Rect(zone.x0, start, zone.x1, end)))
        start = end

    return rooms


def snap(value: float) -> float:
    """Round a cut to 5 cm, so rooms have tidy sizes."""

    return round(round(value / 0.05) * 0.05, 6)
