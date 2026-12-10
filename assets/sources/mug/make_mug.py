"""Makes the mug prefab's 3D model in Blender: a mesh, a painted texture, and a .blend file to keep.

Run from the project folder:
    blender --background --python assets/sources/mug/make_mug.py

It writes:
- assets/prefabs/mug/meshes/mug.obj: the mug's shape, with texture coordinates, for MuJoCo.
- assets/prefabs/mug/textures/mug.png: the mug's colors.
- assets/sources/mug/mug.blend: the Blender file, to open and change by hand later.

Sizes are in meters, with z up, like in MuJoCo. The mug stands on its base at the origin,
with the handle on its +x side.
"""

import math
from pathlib import Path

import bmesh
import bpy

PROJECT = Path(__file__).resolve().parents[3]
PREFAB_FOLDER = PROJECT / "assets" / "prefabs" / "mug"
BLEND_FILE = Path(__file__).resolve().parent / "mug.blend"

RADIUS = 0.04  # Outside radius of the cup.
HEIGHT = 0.095
WALL = 0.005  # Thickness of the cup's wall and base.
SEGMENTS = 48  # Corners around the cup; enough to look round.
HANDLE_RADIUS = 0.026  # From the handle's middle to the middle of its bar.
HANDLE_THICKNESS = 0.0065  # Radius of the handle's bar.
HANDLE_HEIGHT = 0.05  # Height of the handle's middle above the floor.

TEXTURE_SIZE = 512
CREAM = (0.93, 0.89, 0.8, 1.0)
BLUE = (0.18, 0.33, 0.62, 1.0)
HANDLE_UV = (0.5, 0.05)  # A spot in the plain cream part of the texture, for the whole handle.


def main() -> None:
    """Build the mug, paint and map its texture, and save everything."""

    bpy.ops.wm.read_factory_settings(use_empty=True)

    cup = make_cup()
    handle = make_handle()
    map_cup_texture(cup)
    map_handle_texture(handle)
    mug = join_into_mug(cup, handle)

    image = paint_texture()
    add_material(mug, image)
    save_files(mug, image)


def make_cup() -> bpy.types.Object:
    """Make the cup: an open cylinder with a base, given a wall thickness."""

    # A cylinder without its top face is the outside of the cup.
    bpy.ops.mesh.primitive_cylinder_add(vertices=SEGMENTS, radius=RADIUS, depth=HEIGHT, location=(0, 0, HEIGHT / 2))
    cup = bpy.context.active_object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)  # Measure heights from the floor.
    mesh = bmesh.new()
    mesh.from_mesh(cup.data)
    top = [face for face in mesh.faces if face.calc_center_median().z > HEIGHT - 1e-6]
    bmesh.ops.delete(mesh, geom=top, context="FACES_ONLY")
    mesh.to_mesh(cup.data)
    mesh.free()

    # Thicken the shell inward, which gives the inside wall, the rim and the inside of the base.
    solidify = cup.modifiers.new("wall", "SOLIDIFY")
    solidify.thickness = WALL
    solidify.offset = -1.0
    bpy.ops.object.modifier_apply(modifier=solidify.name)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))

    return cup


def make_handle() -> bpy.types.Object:
    """Make the handle: the outer half of a ring, standing upright on the cup's +x side."""

    bpy.ops.mesh.primitive_torus_add(
        major_radius=HANDLE_RADIUS,
        minor_radius=HANDLE_THICKNESS,
        major_segments=32,
        minor_segments=12,
        location=(RADIUS, 0, HANDLE_HEIGHT),
        rotation=(math.pi / 2, 0, 0),
    )
    handle = bpy.context.active_object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Remove the part of the ring that would be hidden inside the cup's wall.
    mesh = bmesh.new()
    mesh.from_mesh(handle.data)
    inside = [vertex for vertex in mesh.verts if vertex.co.x < RADIUS - WALL]
    bmesh.ops.delete(mesh, geom=inside, context="VERTS")
    mesh.to_mesh(handle.data)
    mesh.free()
    bpy.ops.object.shade_smooth()

    return handle


def map_cup_texture(cup: bpy.types.Object) -> None:
    """Wrap the texture around the cup: across goes around the cup, up goes up the cup.

    A face that crosses the seam at the back would stretch over the whole texture,
    so its corners on the far side are moved one full turn over.
    """

    mesh = bmesh.new()
    mesh.from_mesh(cup.data)
    uv_layer = mesh.loops.layers.uv.verify()  # The map Blender made with the shape; the export uses it.

    for face in mesh.faces:
        corners = [(math.atan2(loop.vert.co.y, loop.vert.co.x) / (2 * math.pi)) % 1.0 for loop in face.loops]
        crosses_seam = max(corners) - min(corners) > 0.5
        for loop, u in zip(face.loops, corners):
            if crosses_seam and u < 0.5:
                u += 1.0
            loop[uv_layer].uv = (u, loop.vert.co.z / HEIGHT)

    mesh.to_mesh(cup.data)
    mesh.free()


def map_handle_texture(handle: bpy.types.Object) -> None:
    """Give the whole handle one spot of the texture, so it's plain cream."""

    mesh = bmesh.new()
    mesh.from_mesh(handle.data)
    uv_layer = mesh.loops.layers.uv.verify()  # The map Blender made with the shape; the export uses it.
    for face in mesh.faces:
        for loop in face.loops:
            loop[uv_layer].uv = HANDLE_UV

    mesh.to_mesh(handle.data)
    mesh.free()


def join_into_mug(cup: bpy.types.Object, handle: bpy.types.Object) -> bpy.types.Object:
    """Join the cup and the handle into one object named "mug"."""

    bpy.ops.object.select_all(action="DESELECT")
    handle.select_set(True)
    cup.select_set(True)
    bpy.context.view_layer.objects.active = cup
    bpy.ops.object.join()
    cup.name = cup.data.name = "mug"

    return cup


def paint_texture() -> bpy.types.Image:
    """Paint the texture: cream, with a wide blue band and two thin stripes, and a row of blue dots."""

    image = bpy.data.images.new("mug", TEXTURE_SIZE, TEXTURE_SIZE)
    pixels = []
    for row in range(TEXTURE_SIZE):
        v = (row + 0.5) / TEXTURE_SIZE  # 0 at the cup's base, 1 at its rim.
        for column in range(TEXTURE_SIZE):
            u = (column + 0.5) / TEXTURE_SIZE  # Once around the cup.
            pixels.extend(texture_color(u, v))

    image.pixels = pixels

    return image


def texture_color(u: float, v: float) -> tuple[float, float, float, float]:
    """Return the color at one spot of the texture."""

    in_band = 0.62 < v < 0.8
    in_stripe = 0.84 < v < 0.86 or 0.56 < v < 0.58
    # Twelve dots around the cup, between the lower stripe and the base.
    dot_u, dot_v = (u * 12) % 1.0 - 0.5, (v - 0.35) * 12 / (2 * math.pi * RADIUS / HEIGHT)
    in_dot = dot_u**2 + dot_v**2 < 0.25**2

    return BLUE if in_band or in_stripe or in_dot else CREAM


def add_material(mug: bpy.types.Object, image: bpy.types.Image) -> None:
    """Give the mug a material that shows the texture, so it looks right in Blender too."""

    material = bpy.data.materials.new("mug")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    material.node_tree.links.new(texture.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
    mug.data.materials.append(material)


def save_files(mug: bpy.types.Object, image: bpy.types.Image) -> None:
    """Write the texture, the mesh for MuJoCo, and the .blend file."""

    (PREFAB_FOLDER / "meshes").mkdir(parents=True, exist_ok=True)
    (PREFAB_FOLDER / "textures").mkdir(parents=True, exist_ok=True)

    image.filepath_raw = str(PREFAB_FOLDER / "textures" / "mug.png")
    image.file_format = "PNG"
    image.save()

    # MuJoCo reads only the shape and texture coordinates; the material is set in the MJCF file.
    bpy.ops.object.select_all(action="DESELECT")
    mug.select_set(True)
    bpy.ops.wm.obj_export(
        filepath=str(PREFAB_FOLDER / "meshes" / "mug.obj"),
        export_selected_objects=True,
        export_materials=False,
        export_uv=True,
        export_normals=True,
        forward_axis="Y",
        up_axis="Z",
    )

    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_FILE))


main()
