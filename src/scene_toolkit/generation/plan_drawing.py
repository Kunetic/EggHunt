"""Draws generated apartments from above as SVG pictures, and gathers them on one web page for review.

Each picture shows the rooms with their names and areas, the walls (outer walls darker), the windows in blue,
and each door's leaf swung open with the arc it sweeps. Doors to the outside are drawn in red.
Furniture is drawn as brown outlines named by its role, and the volumes props fill as dashed green outlines.
The pictures are plain SVG inside a plain HTML page, so any browser shows them without extra software.
"""

import html
import math

from scene_toolkit.generation.apartment_generator import GeneratedApartment
from scene_toolkit.generation.furniture_space import footprint_rect, turned
from scene_toolkit.generation.room_program import PlacedRoom
from scene_toolkit.layout.layout_file import Layout, Opening, Wall
from scene_toolkit.layout.placed_objects import ObjectAnchor
from scene_toolkit.placement.poses import resolve_poses
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.task.task_file import RobotStart, Task

SCALE = 32  # Pixels per meter.
ROBOT_RADIUS = 0.26  # Meters; the robot's start is drawn as a circle this size.
EGG_DOT = 4  # Pixels; the radius of the dot marking a slot eggs hide in.
PADDING = 20  # Pixels around the drawing.
ROOM_COLORS = {
    "living": "#f3e7c9",
    "kitchen": "#f6d6c2",
    "dining": "#efdcb2",
    "bedroom": "#d9e6f2",
    "bathroom": "#d4efe9",
    "hallway": "#eeeeee",
    "storage": "#e2dfdb",
}


def draw_apartment(apartment: GeneratedApartment, catalog: PrefabCatalog, task: Task | None = None) -> str:
    """Return an SVG picture of an apartment seen from above, with its furniture, and a task's robot start and the
    slots its eggs hide in."""

    layout = apartment.layout
    xs = [node.x for node in layout.nodes.values()]
    ys = [node.y for node in layout.nodes.values()]
    width, depth = max(xs) - min(xs), max(ys) - min(ys)

    # SVG's y runs down the page, so the plan is flipped to keep north up.
    def at(x: float, y: float) -> tuple[float, float]:
        return round(PADDING + (x - min(xs)) * SCALE, 1), round(PADDING + (max(ys) - y) * SCALE, 1)

    parts = [draw_room(room, at) for room in apartment.rooms]
    walls = {wall.id: wall for wall in layout.walls}
    parts += [draw_wall(layout, wall, at) for wall in layout.walls]
    parts += [draw_opening(layout, walls[opening.wall], opening, at) for opening in layout.openings]
    parts += draw_furniture(layout, catalog, at)
    parts += [draw_start(task.robot_start, at), *draw_egg_spots(layout, task, catalog, at)] if task else []
    size = (round(width * SCALE + 2 * PADDING), round(depth * SCALE + 2 * PADDING))

    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{size[0]}" height="{size[1]}">{"".join(parts)}</svg>'


def draw_room(room: PlacedRoom, at) -> str:
    """Draw a room's floor, every rectangle of it, with its name and area in the middle of its main rectangle."""

    color = ROOM_COLORS.get(room.kind, "#ffffff")
    floors = []
    for part in room.parts:
        (left, top), (right, bottom) = at(part.x0, part.y1), at(part.x1, part.y0)
        floors.append(f'<rect x="{left}" y="{top}" width="{right - left}" height="{bottom - top}" fill="{color}"/>')

    (left, top), (right, bottom) = at(room.main.x0, room.main.y1), at(room.main.x1, room.main.y0)
    middle_x, middle_y = (left + right) / 2, (top + bottom) / 2
    label = html.escape(room.name.split("_")[0] if room.kind == "storage" else room.name.replace("_", " + "))

    return "".join(floors) + (
        f'<text x="{middle_x}" y="{middle_y}" font-size="11" text-anchor="middle">{label}</text>'
        f'<text x="{middle_x}" y="{middle_y + 13}" font-size="10" text-anchor="middle" fill="#666">'
        f"{room.area:.1f} m²</text>"
    )


def draw_wall(layout: Layout, wall: Wall, at) -> str:
    """Draw a wall as a thick line, broken where its doors and windows are."""

    start, end = layout.wall_ends(wall)
    length = layout.wall_length(wall)
    color = "#333" if wall.thickness > 0.15 else "#777"
    cuts = sorted((opening.offset, opening.offset + opening.width) for opening in layout.openings_in(wall))

    # Draw the pieces of wall between the openings.
    lines, done = [], 0.0
    for low, high in [*cuts, (length, length)]:
        if low > done:
            (x1, y1), (x2, y2) = at(*point_along(start, end, length, done)), at(*point_along(start, end, length, low))
            lines.append(
                f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" '
                f'stroke-width="{wall.thickness * SCALE:.1f}" stroke-linecap="square"/>'
            )
        done = max(done, high)

    return "".join(lines)


def draw_opening(layout: Layout, wall: Wall, opening: Opening, at) -> str:
    """Draw a window as a blue bar, or a door as its leaf swung open and the arc its free edge sweeps."""

    start, end = layout.wall_ends(wall)
    length = layout.wall_length(wall)
    near = point_along(start, end, length, opening.offset)
    far = point_along(start, end, length, opening.offset + opening.width)
    if opening.type == "window":
        (x1, y1), (x2, y2) = at(*near), at(*far)
        return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#4a90d9" stroke-width="{wall.thickness * SCALE * 0.5:.1f}"/>'

    # The leaf stands open at a right angle from its hinge, toward the side it swings to.
    hinge, free = (near, far) if opening.hinged_at_start else (far, near)
    along = ((end.x - start.x) / length, (end.y - start.y) / length)
    side = 1 if opening.swing == "left" else -1
    normal = (-along[1] * side, along[0] * side)
    leaf_end = (hinge[0] + normal[0] * opening.width, hinge[1] + normal[1] * opening.width)
    color = "#c0392b" if wall.thickness > 0.15 else "#8e44ad"

    (hx, hy), (fx, fy), (lx, ly) = at(*hinge), at(*free), at(*leaf_end)
    radius = opening.width * SCALE
    # The arc runs from the shut leaf's free edge to the open leaf's end, around the hinge. The picture is flipped,
    # so a turn the plan's way (counterclockwise) shows counterclockwise in SVG terms, which is its sweep 0.
    cross = (free[0] - hinge[0]) * normal[1] - (free[1] - hinge[1]) * normal[0]
    sweep = 0 if cross > 0 else 1

    return (
        f'<line x1="{hx}" y1="{hy}" x2="{lx}" y2="{ly}" stroke="{color}" stroke-width="2"/>'
        f'<path d="M {fx} {fy} A {radius:.1f} {radius:.1f} 0 0 {sweep} {lx} {ly}" fill="none" stroke="{color}" '
        'stroke-width="1" stroke-dasharray="3,2"/>'
    )


def point_along(start, end, length: float, distance: float) -> tuple[float, float]:
    """Return the point a distance along a wall from its start node."""

    share = distance / length

    return start.x + (end.x - start.x) * share, start.y + (end.y - start.y) * share


def draw_furniture(layout: Layout, catalog: PrefabCatalog, at) -> list[str]:
    """Draw every piece's footprint with its role, and every volume on a slot as a dashed outline."""

    poses = resolve_poses(layout, layout.objects, catalog)
    shapes = []
    for item in layout.objects:
        rect = footprint_rect(poses[item.id], catalog.describe(item.prefab, item.params).footprint)
        role = html.escape(item.id.rstrip("0123456789").replace("_", " "))
        shapes.append(svg_rect(rect, at, 'fill="#c8a27a" fill-opacity="0.55" stroke="#6b4a2b" stroke-width="1"'))
        (left, top), (right, bottom) = at(rect.x0, rect.y1), at(rect.x1, rect.y0)
        shapes.append(
            f'<text x="{(left + right) / 2}" y="{(top + bottom) / 2 + 3}" font-size="8" text-anchor="middle" '
            f'fill="#3d2a17">{role}</text>'
        )

    # A volume's outline is its slot's, as the slot ends up with its piece.
    by_id = {item.id: item for item in layout.objects}
    for volume in layout.volumes:
        if isinstance(volume.anchor, ObjectAnchor) and volume.anchor.slot and volume.anchor.object in by_id:
            host = by_id[volume.anchor.object]
            pose = poses[host.id]
            slot = catalog.describe(host.prefab, host.params).slots[volume.anchor.slot]
            half_x, half_y = abs(slot.half_size[0]), abs(slot.half_size[1])
            footprint = (
                slot.center[0] - half_x,
                slot.center[0] + half_x,
                slot.center[1] - half_y,
                slot.center[1] + half_y,
            )
            shapes.append(
                svg_rect(footprint_rect(pose, footprint), at, 'fill="none" stroke="#2e8b57" stroke-dasharray="2,2"')
            )

    return shapes


def svg_rect(rect, at, style: str) -> str:
    """Return an SVG rectangle for a rectangle on the plan."""

    (left, top), (right, bottom) = at(rect.x0, rect.y1), at(rect.x1, rect.y0)

    return f'<rect x="{left}" y="{top}" width="{round(right - left, 1)}" height="{round(bottom - top, 1)}" {style}/>'


def draw_start(start: RobotStart, at) -> str:
    """Draw where the robot starts: a circle its size, with a line to the way it faces."""

    x, y = at(start.x, start.y)
    heading = math.radians(start.rotation)
    tip = at(start.x + ROBOT_RADIUS * math.cos(heading), start.y + ROBOT_RADIUS * math.sin(heading))
    color = 'stroke="#e07b00" stroke-width="2"'

    return (
        f'<circle cx="{x}" cy="{y}" r="{ROBOT_RADIUS * SCALE:.1f}" fill="#ffb347" fill-opacity="0.6" {color}/>'
        f'<line x1="{x}" y1="{y}" x2="{tip[0]}" y2="{tip[1]}" {color}/>'
    )


def draw_egg_spots(layout: Layout, task: Task, catalog: PrefabCatalog, at) -> list[str]:
    """Draw a yellow dot in the middle of every slot a task's volume hides eggs in."""

    poses = resolve_poses(layout, layout.objects, catalog)
    pieces = {item.id: item for item in layout.objects}
    dots = []
    for volume in task.volumes:
        anchor = volume.anchor
        if isinstance(anchor, ObjectAnchor) and anchor.slot and anchor.object in pieces:
            piece = pieces[anchor.object]
            slot = catalog.describe(piece.prefab, piece.params).slots[anchor.slot]
            x, y = at(*turned(slot.center[0], slot.center[1], poses[piece.id]))
            dots.append(f'<circle cx="{x}" cy="{y}" r="{EGG_DOT}" fill="#ffd400" stroke="#8a6d00" stroke-width="1"/>')

    return dots


def review_page(
    apartments: list[GeneratedApartment],
    folders: list[str],
    catalog: PrefabCatalog,
    tasks: list[Task] | None = None,
) -> str:
    """Return a web page with every apartment's picture and a short description, in a grid."""

    cards = []
    for apartment, folder, task in zip(apartments, folders, tasks or [None] * len(apartments)):
        layout = apartment.layout
        xs = [node.x for node in layout.nodes.values()]
        ys = [node.y for node in layout.nodes.values()]
        doors = sum(opening.type == "door" for opening in layout.openings)
        windows = len(layout.openings) - doors
        shape = "L-shape" if apartment.l_shape else "rectangle"
        caption = (
            f"<b>seed {apartment.seed}</b> · {max(xs) - min(xs):.1f} × {max(ys) - min(ys):.1f} m {shape} · "
            f"{apartment.window_sides} window side{'s' if apartment.window_sides > 1 else ''} · "
            f"{doors} doors, {windows} windows · {apartment.tries} tr{'ies' if apartment.tries > 1 else 'y'}"
            f"<br><code>{html.escape(folder)}</code>"
        )
        cards.append(f'<div class="card">{draw_apartment(apartment, catalog, task)}<p>{caption}</p></div>')

    style = (
        "body{font-family:sans-serif;margin:20px;background:#fafafa}"
        ".grid{display:flex;flex-wrap:wrap;gap:20px;align-items:flex-start}"
        ".card{background:white;border:1px solid #ddd;border-radius:6px;padding:10px}"
        ".card p{font-size:13px;margin:6px 0 0;max-width:420px}"
    )
    legend = (
        "<p>Dark walls face outside, grey walls are inside. Blue: windows. "
        "Red: doors to the outside, purple: inside doors, each drawn swung open with the arc it sweeps. "
        "Brown: furniture; dashed green: volumes that props fill. Orange: where the robot starts, and the way it faces. Yellow: slots where eggs hide.</p>"
    )

    return (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Generated layouts</title><style>{style}</style>"
        f"</head><body><h1>Generated layouts</h1>{legend}<div class='grid'>{''.join(cards)}</div></body></html>"
    )
