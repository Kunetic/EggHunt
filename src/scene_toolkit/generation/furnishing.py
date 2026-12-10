"""Furnishes a generated apartment: places furniture in its rooms, and volumes on the furniture for props.

Each room gets the sets of pieces the furniture rules give its kind (see furniture_rules.py). Pieces are placed
in order, each where it fits, keeping clear of walls, doorways, windows it would block, and the pieces before it
and the floor kept free in front of them:
- a wall piece stands with its back against a wall of the room, anchored to that wall, at a random spot;
- a front_of piece stands a gap in front of its host, anchored to it, like a coffee table before the couch;
- a center piece stands on open floor, with room all round it, like a dining table;
- around pieces are chairs, anchored to their host table, along its sides, or seats like armchairs and a second
  couch, anchored a gap off some sides of their host, like a coffee table, facing it. Seats always leave one side
  of their host free, for the robot to reach its top from.
A piece with a smallest room area only goes in rooms at least that big.
A piece that doesn't fit is left out. Then a check handed in by the caller (the robot's, see egghunt) names the
pieces and volumes that keep the robot from getting where it must; those are taken out, with everything anchored
to them, until the check passes. Last, every room gets its ceiling lights, when the rules have them
(see room_lights.py). The same apartment and seed always give the same furniture.
"""

import math
import random
from collections.abc import Callable
from dataclasses import replace

from scene_toolkit.generation.apartment_generator import GeneratedApartment
from scene_toolkit.generation.furniture_rules import FurnitureRules, PieceRule, draw_params
from scene_toolkit.generation.furniture_space import (
    RoomSpace,
    footprint_rect,
    free_of,
    front_zone,
    inside_room,
    overlaps,
    room_space,
)
from scene_toolkit.generation.plan_geometry import Rect
from scene_toolkit.generation.room_lights import hang_room_lights
from scene_toolkit.generation.room_program import PlacedRoom
from scene_toolkit.layout.layout_file import Layout, Wall
from scene_toolkit.layout.placed_objects import FloorAnchor, ObjectAnchor, PlacedObject, WallAnchor
from scene_toolkit.layout.volumes import Volume
from scene_toolkit.placement.poses import Pose, resolve_poses
from scene_toolkit.prefabs.prefab_info import PrefabCatalog

# Tells which pieces and volumes of a furnished layout to take out, so the robot can get where it must.
FurnitureCheck = Callable[[Layout, list[PlacedRoom]], set[str]]

SEED_OFFSET = 1_000_003  # Furniture draws from its own random generator, made from the apartment's seed and this.
WALL_TRIES = 12  # Random spots tried along each wall for a wall piece.
CENTER_STEP = 0.1  # Meters between the spots tried for a center piece.
CHAIR_SPACING = 0.6  # Meters of table edge each chair takes.
CHAIR_OUT = 0.15  # Meters a chair's middle stands out past the table's edge; its seat tucks partly under.
MOST_CHECKS = 30  # How many rounds of the robot's check to run before giving up.


def furnish_apartment(
    apartment: GeneratedApartment, rules: FurnitureRules, catalog: PrefabCatalog, check: FurnitureCheck | None = None
) -> Layout:
    """Return the apartment's layout with furniture and volumes added."""

    rng = random.Random(apartment.seed + SEED_OFFSET)
    furnisher = Furnisher(apartment.layout, catalog, rng)
    for room in apartment.rooms:
        furnisher.furnish_room(room, pieces_for(room, apartment.rooms, rules))
    layout = make_way(furnisher.layout, apartment, check)

    return hang_room_lights(layout, apartment.rooms, rules.lights) if rules.lights else layout


def make_way(layout: Layout, apartment: GeneratedApartment, check: FurnitureCheck | None) -> Layout:
    """Take out what keeps the robot from getting around, until nothing does."""

    for _ in range(MOST_CHECKS if check else 0):
        dropped = check(layout, apartment.rooms)
        if not dropped:
            return layout
        layout = without(layout, dropped)
    if check and check(layout, apartment.rooms):
        raise ValueError(f"Seed {apartment.seed}: the furniture still blocks the robot after {MOST_CHECKS} checks")

    return layout


def pieces_for(room: PlacedRoom, rooms: list[PlacedRoom], rules: FurnitureRules) -> list[PieceRule]:
    """List the pieces a room gets: its kind's sets, and for a living room also the sets of the day rooms the
    apartment doesn't have, since it serves as them. Pieces it always gets come first, so the ones it only gets by
    chance can't take their floor."""

    set_names = list(rules.room_sets.get(room.kind, []))
    if room.kind == "living":
        kinds = {other.kind for other in rooms}
        set_names += [name for kind in ("kitchen", "dining") if kind not in kinds for name in rules.room_sets[kind]]
    pieces = [piece for name in set_names for piece in rules.sets[name]]

    return sorted(pieces, key=lambda piece: piece.chance < 1.0)


def without(layout: Layout, dropped: set[str]) -> Layout:
    """Take objects and volumes out of a layout, with everything anchored to them."""

    gone = set(dropped)
    while True:
        hanging = {item.id for item in [*layout.objects, *layout.volumes] if anchored_to(item, gone)} - gone
        if not hanging:
            break
        gone |= hanging
    objects = [item for item in layout.objects if item.id not in gone]

    return replace(layout, objects=objects, volumes=[volume for volume in layout.volumes if volume.id not in gone])


def anchored_to(item: PlacedObject | Volume, ids: set[str]) -> bool:
    """Tell whether an object or volume is anchored to one of some objects."""

    return isinstance(item.anchor, ObjectAnchor) and item.anchor.object in ids


class Furnisher:
    """Places pieces room by room, keeping the layout with everything placed so far."""

    def __init__(self, layout: Layout, catalog: PrefabCatalog, rng: random.Random) -> None:
        self.layout = layout
        self.catalog = catalog
        self.rng = rng
        self.taken_sides: dict[str, set[str]] = {}  # The sides of each piece that other pieces stand at, by its id.

    def furnish_room(self, room: PlacedRoom, rules: list[PieceRule]) -> None:
        """Place a room's pieces in order, each by chance, leaving out any that doesn't fit."""

        space = room_space(self.layout, room)
        bodies: dict[str, Rect] = {}  # The floor each of the room's pieces stands on, by its id.
        zones: dict[str, Rect] = {}  # The floor kept free in front of (or around) each piece, by its id.
        roles: dict[str, str] = {}  # The id of the piece that plays each role, for pieces placed relative to it.
        for rule in rules:
            if room.area < rule.min_area or self.rng.random() >= rule.chance:
                continue
            if rule.place == "around" and rule.sides:
                self.place_seats(rule, roles.get(rule.host), space, bodies, zones)
                continue
            if rule.place == "around":
                self.place_chairs(rule, roles.get(rule.host), space, bodies)
                continue

            placed = self.place_piece(rule, room, space, list(bodies.values()), zones, roles)
            if not placed and rule.chance >= 1.0:  # A piece the room must have may crowd a doorway a little.
                tight = room_space(self.layout, room, tight=True)
                placed = self.place_piece(rule, room, tight, list(bodies.values()), zones, roles)
            if placed:
                item, body, zone = placed
                self.add(item, rule)
                bodies[item.id] = body
                if zone:
                    zones[item.id] = zone
                roles[rule.role] = item.id
                if rule.place == "front_of":
                    self.taken_sides[item.id] = {"back"}  # Its back faces its host.

    def place_piece(
        self,
        rule: PieceRule,
        room: PlacedRoom,
        space: RoomSpace,
        bodies: list[Rect],
        zones: dict[str, Rect],
        roles: dict[str, str],
    ) -> tuple[PlacedObject, Rect, Rect | None] | None:
        """Find a spot for one piece, or return None when it doesn't fit."""

        for params in self.params_to_try(rule):
            if rule.place == "wall":
                placed = self.against_a_wall(rule, params, room, space, bodies, list(zones.values()))
            elif rule.place == "center":
                placed = self.in_the_open(rule, params, space, bodies, list(zones.values()))
            else:
                host = roles.get(rule.host)
                if host is None:
                    return None
                others = [zone for item_id, zone in zones.items() if item_id != host]
                placed = self.in_front_of(rule, params, host, space, bodies, others)
            if placed:
                return placed

        return None

    def params_to_try(self, rule: PieceRule) -> list[dict]:
        """Draw a piece's settings, then its smallest settings to try when those don't fit; a piece made of units is
        tried from the most units down to the fewest."""

        params = draw_params(self.rng, rule.params)
        if rule.units is None:
            return [params, smallest_params(rule.params)]

        most = self.rng.randint(*rule.units)
        tries = []
        for units in range(most, rule.units[0] - 1, -1):
            size = [round(units * rule.unit_width, 2), *params["size"][1:]]
            tries.append({**params, "size": size, "units": units})

        return tries

    def against_a_wall(
        self, rule: PieceRule, params: dict, room: PlacedRoom, space: RoomSpace, bodies: list[Rect], zones: list[Rect]
    ) -> tuple[PlacedObject, Rect, Rect | None] | None:
        """Try random spots along the room's walls for a piece with its back against one."""

        walls = [(wall, side) for wall in self.layout.walls if (side := side_facing(self.layout, wall, room))]
        self.rng.shuffle(walls)
        prefix = self.prefix(rule)
        for wall, side in walls:
            length = self.layout.wall_length(wall)
            for _ in range(WALL_TRIES):
                along = round(self.rng.uniform(0.0, length), 2)
                item = PlacedObject(self.layout.new_id(prefix), rule.prefab, WallAnchor(wall.id, side, along), params)
                placed = self.check_spot(item, rule, space, bodies, zones)
                if placed:
                    return placed

        return None

    def in_the_open(
        self, rule: PieceRule, params: dict, space: RoomSpace, bodies: list[Rect], zones: list[Rect]
    ) -> tuple[PlacedObject, Rect, Rect | None] | None:
        """Pick a random spot in the room's main rectangle where a piece has clear floor all round it."""

        info = self.catalog.describe(rule.prefab, params)
        main = max(space.parts, key=lambda part: part.area)
        spots = []
        for rotation in (0, 90):
            for x in steps(main.x0, main.x1):
                for y in steps(main.y0, main.y1):
                    pose = Pose(x, y, 0.0, math.radians(rotation))
                    body = footprint_rect(pose, info.footprint)
                    around = grown(body, rule.clear)
                    # The room for chairs all round may reach into a doorway's strip; chairs there are left out.
                    blocked = [*space.walls, *bodies, *zones]
                    clear = inside_room(around, space) and not any(overlaps(around, other) for other in blocked)
                    if clear and free_of(body, space, info.height, []):
                        spots.append((x, y, rotation, body, around))
        if not spots:
            return None

        x, y, rotation, body, around = self.rng.choice(spots)
        item = PlacedObject(self.layout.new_id(self.prefix(rule)), rule.prefab, FloorAnchor(x, y, rotation), params)

        return item, body, around

    def in_front_of(
        self, rule: PieceRule, params: dict, host_id: str, space: RoomSpace, bodies: list[Rect], zones: list[Rect]
    ) -> tuple[PlacedObject, Rect, Rect | None] | None:
        """Place a piece a gap in front of its host, facing the same way, if the spot is free."""

        host = next(item for item in self.layout.objects if item.id == host_id)
        host_front = self.catalog.describe(host.prefab, host.params).footprint[2]
        back = self.catalog.describe(rule.prefab, params).footprint[3]
        anchor = ObjectAnchor(host_id, 0.0, round(host_front - rule.gap - back, 3), 0.0)
        item = PlacedObject(self.layout.new_id(self.prefix(rule)), rule.prefab, anchor, params)

        return self.check_spot(item, rule, space, bodies, zones)

    def check_spot(
        self, item: PlacedObject, rule: PieceRule, space: RoomSpace, bodies: list[Rect], zones: list[Rect]
    ) -> tuple[PlacedObject, Rect, Rect | None] | None:
        """Return the piece with its floor and the floor kept free in front of it, if both fit where it stands."""

        info = self.catalog.describe(item.prefab, item.params)
        pose = resolve_poses(self.layout, [*self.layout.objects, item], self.catalog)[item.id]
        body = footprint_rect(pose, info.footprint)
        if not free_of(body, space, info.height, [*bodies, *zones]):
            return None

        # The floor in front must stay in the room, off the walls and the other pieces.
        zone = front_zone(pose, info.footprint, rule.front_clear)
        if zone and (not inside_room(zone, space) or any(overlaps(zone, other) for other in [*space.walls, *bodies])):
            return None

        return item, body, zone

    def place_chairs(self, rule: PieceRule, table_id: str | None, space: RoomSpace, bodies: dict[str, Rect]) -> None:
        """Set chairs along the long sides of their table, and at its ends when it's long, all facing it, leaving out
        any that would stand in a doorway's strip, a wall or another piece."""

        if table_id is None:
            return
        table = next(item for item in self.layout.objects if item.id == table_id)
        width, depth = table.params["size"][0], table.params["size"][1]
        params = draw_params(self.rng, rule.params)
        per_side = max(1, int(width // CHAIR_SPACING))

        # A chair's front is its -y side, so a chair on the table's -y side turns half round to face it.
        spots = []
        for number in range(per_side):
            x = -width / 2 + (number + 0.5) * width / per_side
            spots += [(x, -depth / 2 - CHAIR_OUT, 180.0), (x, depth / 2 + CHAIR_OUT, 0.0)]
        if width >= 1.6:
            spots += [(-width / 2 - CHAIR_OUT, 0.0, 90.0), (width / 2 + CHAIR_OUT, 0.0, -90.0)]
        info = self.catalog.describe(rule.prefab, params)
        others = [body for item_id, body in bodies.items() if item_id != table_id]  # A chair tucks under its table.
        for x, y, rotation in spots:
            anchor = ObjectAnchor(table_id, round(x, 3), round(y, 3), rotation)
            chair = PlacedObject(self.layout.new_id(self.prefix(rule)), rule.prefab, anchor, params)
            pose = resolve_poses(self.layout, [*self.layout.objects, chair], self.catalog)[chair.id]
            body = footprint_rect(pose, info.footprint)
            if free_of(body, space, info.height, others):
                self.add(chair, rule)
                bodies[chair.id] = body
                others.append(body)

    def place_seats(
        self,
        rule: PieceRule,
        host_id: str | None,
        space: RoomSpace,
        bodies: dict[str, Rect],
        zones: dict[str, Rect],
    ) -> None:
        """Set seats a gap off some of the sides of their host, each facing it, up to the rule's count, always leaving
        one of the host's four sides free, and leaving out any seat that doesn't fit."""

        if host_id is None:
            return
        host = next(item for item in self.layout.objects if item.id == host_id)
        min_x, max_x, min_y, max_y = self.catalog.describe(host.prefab, host.params).footprint
        params = draw_params(self.rng, rule.params)
        front = -self.catalog.describe(rule.prefab, params).footprint[2]  # From a seat's middle to its front.

        # A seat's front is its -y side; each spot turns it to face the host.
        spots = {
            "left": (min_x - rule.gap - front, (min_y + max_y) / 2, 90.0),
            "right": (max_x + rule.gap + front, (min_y + max_y) / 2, -90.0),
            "opposite": ((min_x + max_x) / 2, min_y - rule.gap - front, 180.0),
        }
        sides = list(rule.sides)
        self.rng.shuffle(sides)
        wanted = self.rng.randint(*rule.count) if rule.count else len(sides)
        taken = self.taken_sides.setdefault(host_id, set())

        # The floor kept free before the host and the piece it stands in front of is where seats go.
        near = {host_id, host.anchor.object if isinstance(host.anchor, ObjectAnchor) else None}
        kept_free = [zone for item_id, zone in zones.items() if item_id not in near]
        placed = 0
        for side in sides:
            if placed == wanted or len(taken) >= 3:
                break
            if side in taken:
                continue
            x, y, rotation = spots[side]
            anchor = ObjectAnchor(host_id, round(x, 3), round(y, 3), rotation)
            seat = PlacedObject(self.layout.new_id(self.prefix(rule)), rule.prefab, anchor, params)
            spot = self.check_spot(seat, rule, space, list(bodies.values()), kept_free)
            if spot:
                self.add(seat, rule)
                bodies[seat.id] = spot[1]
                taken.add(side)
                placed += 1

    def add(self, item: PlacedObject, rule: PieceRule) -> None:
        """Add a piece to the layout, with a volume on each of its slots the rule gives props for."""

        volumes = list(self.layout.volumes)
        self.layout = replace(self.layout, objects=[*self.layout.objects, item])
        slots = self.catalog.describe(item.prefab, item.params).slots
        for volume_rule in rule.volumes:
            if volume_rule.slot in slots:
                anchor = ObjectAnchor(item.id, 0.0, 0.0, 0.0, volume_rule.slot)
                volume = Volume(self.layout.new_id("volume"), anchor, None, volume_rule.prefabs, volume_rule.count)
                volumes.append(volume)
                self.layout = replace(self.layout, volumes=volumes)

    @staticmethod
    def prefix(rule: PieceRule) -> str:
        """Return the id prefix for a piece: its role, like "couch" or "dining_table"."""

        return rule.role


def side_facing(layout: Layout, wall: Wall, room: PlacedRoom) -> str | None:
    """Return the side of a wall that faces into a room ("left" or "right"), or None when the room isn't beside it."""

    start, end = layout.wall_ends(wall)
    length = layout.wall_length(wall)
    middle = ((start.x + end.x) / 2, (start.y + end.y) / 2)
    left = (-(end.y - start.y) / length, (end.x - start.x) / length)
    out = wall.thickness / 2 + 0.05
    for side, sign in (("left", 1), ("right", -1)):
        point = (middle[0] + left[0] * out * sign, middle[1] + left[1] * out * sign)
        if any(part.contains(point) for part in room.parts):
            return side

    return None


def smallest_params(params: dict) -> dict:
    """Return a piece's settings with every range at its low end."""

    return {
        name: [item[0] if isinstance(item, list) else item for item in value] if isinstance(value, list) else value
        for name, value in params.items()
    }


def steps(low: float, high: float) -> list[float]:
    """Return evenly spaced spots from low to high, CENTER_STEP apart."""

    count = int((high - low) / CENTER_STEP)

    return [round(low + number * CENTER_STEP, 2) for number in range(1, count)]


def grown(rect: Rect, margin: float) -> Rect:
    """Return a rectangle grown by a margin on every side."""

    return Rect(rect.x0 - margin, rect.y0 - margin, rect.x1 + margin, rect.y1 + margin)
