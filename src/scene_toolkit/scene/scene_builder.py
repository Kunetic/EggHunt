"""Builds a MuJoCo scene from a layout: the apartment, with nothing in it that belongs to a task.

It takes a layout (walls, doors, windows, objects) and returns a MuJoCo model
specification (MjSpec), plus where each object ended up.
A task can hand in its own objects too, so they're placed together with the layout's;
it can then add things that aren't prefabs, like a robot.
Walls with doors and windows are cut into boxes by wall_geometry; doors get frames and leaves from doors.py,
windows frames from windows.py.
Each object is a prefab from a prefab catalog, placed where its anchor puts it (see poses.py).

Walls and corner posts are in geom group 1, so viewers can hide them
(in MuJoCo's viewer, press 1) to look into the rooms.
The ceiling is in geom group 4, which viewers hide until it's turned on (press 4), for views from inside the rooms.
(Group 3 is left to models' collision shapes, like the robot's.)
A second, fully see-through ceiling is always there, so the sun never shines into the rooms from above:
Filament still draws its shadow, while viewers skip it when picking things. The classic renderer skips it entirely.
The sky, sunlight and shadows come from the scene's visuals (see sky.py and visual_settings.py).
When the catalog has materials, the visuals also pick the ground's, and each room's floor and walls
(see room_finishes.py); a layout without rooms gets a room floor all over instead of the ground.
"""

from collections import Counter
from dataclasses import dataclass

import mujoco

from scene_toolkit.layout.layout_file import Layout
from scene_toolkit.layout.placed_objects import PlacedObject
from scene_toolkit.placement.poses import resolve_poses
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.prefabs.prefab_loader import PlacedPrefab, place_prefab
from scene_toolkit.scene.doors import add_doors
from scene_toolkit.scene.materials import MaterialLibrary, share_materials
from scene_toolkit.scene.room_finishes import add_room_floors, add_wall_finishes
from scene_toolkit.scene.shapes import add_box
from scene_toolkit.scene.sky import add_sky, add_sun_and_fill, turn_off_ambient_occlusion, use_soft_shadows
from scene_toolkit.scene.visual_settings import ROOM_LIGHT, SceneVisuals, pick_material
from scene_toolkit.scene.wall_geometry import Box, Gap, calculate_wall_boxes
from scene_toolkit.scene.windows import add_windows

FLOOR_MARGIN = 1.0  # Meters of extra floor around the outermost walls.
WALL_GROUP = 1
WALL_COLOR = [0.85, 0.85, 0.82, 1.0]
CEILING_GROUP = 4
CEILING_THICKNESS = 0.1  # Meters.
CLASSIC_ROOM_LIGHT_SHARE = 0.3  # How much of its color a room light's diffuse light is, in the classic renderer.


@dataclass(frozen=True)
class BuiltScene:
    """A scene, ready to have more added and then be compiled, with the objects placed in it by id."""

    spec: mujoco.MjSpec
    objects: dict[str, PlacedPrefab]


def build_scene(
    layout: Layout,
    catalog: PrefabCatalog,
    extra_objects: list[PlacedObject] | None = None,
    visuals: SceneVisuals | None = None,
) -> BuiltScene:
    """Turn a layout into a MuJoCo scene of the apartment and its objects, plus any extra objects, like a task's.

    Without visuals, the scene gets the default daylight.
    """

    scene = mujoco.MjSpec()
    scene.modelname = "scene"

    visuals = visuals or SceneVisuals()
    ground = add_ground_material(scene, layout, visuals, catalog.materials) if catalog.materials else None
    add_floor(scene, layout, ground)
    add_daylight(scene, layout, visuals)
    add_ceiling(scene, layout)
    add_walls(scene, layout)
    add_corner_posts(scene, layout)
    add_doors(scene, layout)
    add_windows(scene, layout, WALL_GROUP)
    if catalog.materials:
        add_room_floors(scene, layout, visuals, catalog.materials)
        add_wall_finishes(scene, layout, visuals, catalog.materials, WALL_GROUP)
    objects = add_objects(scene, layout, [*layout.objects, *(extra_objects or [])], catalog, visuals)
    if catalog.materials:
        share_materials(scene, catalog.materials)
    set_room_lights(scene, visuals)

    return BuiltScene(scene, objects)


def layout_area(layout: Layout) -> tuple[float, float, float, float]:
    """Return the middle and the half sizes of the area the walls cover: x, y, half x, half y."""

    xs = [node.x for node in layout.nodes.values()]
    ys = [node.y for node in layout.nodes.values()]

    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2


def add_ground_material(
    scene: mujoco.MjSpec, layout: Layout, visuals: SceneVisuals, library: MaterialLibrary
) -> str | None:
    """Pick the ground's material, or a room floor's for a layout without rooms, add it to the scene and return its
    name; None when the visuals list none.
    """

    choices = visuals.materials
    material = choices.pick({"default": choices.ground} if layout.rooms else choices.floor, "", visuals.seed, "ground")
    if material is not None:
        library.add_to(scene, material)

    return material


def add_floor(scene: mujoco.MjSpec, layout: Layout, material: str | None = None) -> None:
    """Add a floor under the whole layout, with a margin around it: checkered, or in a material.

    The material must be in the scene already.
    """

    center_x, center_y, half_x, half_y = layout_area(layout)
    half_x, half_y = half_x + FLOOR_MARGIN, half_y + FLOOR_MARGIN
    if material:
        scene.worldbody.add_geom(
            name="floor",
            type=mujoco.mjtGeom.mjGEOM_PLANE,
            pos=[center_x, center_y, 0],
            size=[half_x, half_y, 0.1],
            material=material,
        )
        return

    # A checker texture makes it easy to see the robot move.
    scene.add_texture(
        name="floor_grid",
        type=mujoco.mjtTexture.mjTEXTURE_2D,
        builtin=mujoco.mjtBuiltin.mjBUILTIN_CHECKER,
        rgb1=[0.45, 0.45, 0.45],
        rgb2=[0.5, 0.5, 0.5],
        width=512,
        height=512,
    )
    floor_material = scene.add_material(name="floor", texrepeat=[2, 2], texuniform=True)
    floor_material.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "floor_grid"

    scene.worldbody.add_geom(
        name="floor",
        type=mujoco.mjtGeom.mjGEOM_PLANE,
        pos=[center_x, center_y, 0],
        size=[half_x, half_y, 0.1],
        material="floor",
    )


def add_daylight(scene: mujoco.MjSpec, layout: Layout, visuals: SceneVisuals) -> None:
    """Add the sky, and the sun and fill light shining onto the layout's middle, with soft shadows."""

    center_x, center_y, _, _ = layout_area(layout)
    add_sky(scene, visuals)
    add_sun_and_fill(scene, visuals, (center_x, center_y, 0.0))
    use_soft_shadows(scene)
    turn_off_ambient_occlusion(scene)


def add_ceiling(scene: mujoco.MjSpec, layout: Layout) -> None:
    """Add a ceiling on top of the tallest wall, over the area the walls cover: one in the hidden ceiling group,
    and one that can't be seen but keeps the sun out.

    They're only there to be seen and to cast shadows, so nothing collides with them.
    """

    center_x, center_y, half_x, half_y = layout_area(layout)
    height = max((wall.height for wall in layout.walls), default=0.0)
    for name, color, group in [("ceiling", WALL_COLOR, CEILING_GROUP), ("ceiling_shade", [0, 0, 0, 0], 0)]:
        scene.worldbody.add_geom(
            name=name,
            type=mujoco.mjtGeom.mjGEOM_BOX,
            pos=[center_x, center_y, height + CEILING_THICKNESS / 2],
            size=[half_x, half_y, CEILING_THICKNESS / 2],
            rgba=color,
            group=group,
            contype=0,
            conaffinity=0,
        )


def add_walls(scene: mujoco.MjSpec, layout: Layout) -> None:
    """Add every wall, with holes where its doors and windows are."""

    for wall in layout.walls:
        start, end = layout.wall_ends(wall)
        gaps = [
            Gap(
                start=opening.offset,
                end=opening.offset + opening.width,
                bottom=opening.sill,
                top=opening.sill + opening.height,
            )
            for opening in layout.openings_in(wall)
        ]

        boxes = calculate_wall_boxes((start.x, start.y), (end.x, end.y), wall.thickness, wall.height, gaps)
        for index, box in enumerate(boxes):
            add_box(scene.worldbody, f"{wall.id}_{index}", box, WALL_COLOR, WALL_GROUP)


def add_corner_posts(scene: mujoco.MjSpec, layout: Layout) -> None:
    """Fill the corners where walls meet.

    Walls end exactly at their nodes, which leaves a notch at outside corners.
    A square post at every shared node fills it.
    """

    # Count how many walls use each node.
    wall_count = Counter(node_id for wall in layout.walls for node_id in (wall.start, wall.end))

    for node_id, count in wall_count.items():
        if count < 2:
            continue

        # Size the post to the thickest and tallest wall that meets here.
        walls = [wall for wall in layout.walls if node_id in (wall.start, wall.end)]
        half_width = max(wall.thickness for wall in walls) / 2
        height = max(wall.height for wall in walls)

        node = layout.nodes[node_id]
        post = Box(center=(node.x, node.y, height / 2), half_size=(half_width, half_width, height / 2), yaw=0.0)
        add_box(scene.worldbody, f"post_{node_id}", post, WALL_COLOR, WALL_GROUP)


def add_objects(
    scene: mujoco.MjSpec,
    layout: Layout,
    objects: list[PlacedObject],
    catalog: PrefabCatalog,
    visuals: SceneVisuals | None = None,
) -> dict[str, PlacedPrefab]:
    """Place every object as its prefab, where its anchor puts it, and return them by id.

    With materials in the catalog, an object whose prefab the visuals list materials for gets one of them.
    """

    poses = resolve_poses(layout, objects, catalog)

    placed = {}
    for item in objects:
        pose = poses[item.id]
        params = with_material(item, visuals) if visuals and catalog.materials else item.params
        prefab = catalog.load(item.prefab, params)
        placed[item.id] = place_prefab(scene, prefab, item.id, (pose.x, pose.y, pose.z), pose.yaw)

    return placed


def set_room_lights(scene: mujoco.MjSpec, visuals: SceneVisuals) -> None:
    """Give every room light the visuals' color and brightness; the classic renderer uses a share of the color alone."""

    for light in scene.lights:
        if light.name.rsplit("/", 1)[-1] == ROOM_LIGHT:
            light.diffuse = [CLASSIC_ROOM_LIGHT_SHARE * channel for channel in visuals.room_light_color]
            light.intensity = visuals.room_light_intensity


def with_material(item: PlacedObject, visuals: SceneVisuals) -> dict:
    """Return an object's settings, with a material picked for its prefab, unless it names its own or the visuals
    list none for its prefab."""

    if item.params.get("material") is not None:
        return item.params
    material = pick_material(visuals.materials.furniture.get(item.prefab, []), visuals.seed, f"{item.id}/material")

    return item.params if material is None else {**item.params, "material": material}
