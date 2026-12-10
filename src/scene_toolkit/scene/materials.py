"""Finds materials by name in one or more material folders, and adds them to scenes.

Every material has its own folder, named after it, holding <name>.json and any texture it uses:
- color: red, green, blue (and alpha), from 0 to 1. A texture's colors are multiplied by it, so white keeps them;
- texture: an optional image file in the folder, repeated over surfaces;
- size: the meters one copy of the texture covers, on any surface;
- roughness: from 0 (smooth and glossy) to 1 (dull); metallic: from 0 (not) to 1 (metal), 0 when left out.
The library doesn't know where a project keeps its materials; the project hands it the folders.

A material is added to a scene once, under its own name, however many things use it.
Prefabs name the materials their parts use; placing a prefab renames them after the object, like
"table1/oak", so share_materials points those parts back at the scene's one copy.
"""

import json
from pathlib import Path

import mujoco


class MaterialLibrary:
    """Looks up materials by name, in the order the folders were given."""

    def __init__(self, folders: list[Path]) -> None:
        self.folders = folders

    def find(self, name: str) -> Path:
        """Return the file of the material with this name, or raise a ValueError when there is none."""

        for folder in self.folders:
            path = folder / name / f"{name}.json"
            if path.is_file():
                return path

        raise ValueError(f"No material named '{name}'")

    def names(self) -> list[str]:
        """Return the names of all materials in the folders, sorted, each name once."""

        return sorted(
            {path.stem for folder in self.folders for path in folder.glob("*/*.json") if path.stem == path.parent.name}
        )

    def add_to(self, scene: mujoco.MjSpec, name: str) -> None:
        """Add a material, and its texture, to a scene, unless the scene has it already."""

        if scene.material(name):
            return

        path = self.find(name)
        data = json.loads(path.read_text())
        color = data["color"] if len(data["color"]) == 4 else [*data["color"], 1.0]
        material = scene.add_material(
            name=name, rgba=color, roughness=data["roughness"], metallic=data.get("metallic", 0.0)
        )
        if "texture" in data:
            scene.add_texture(name=name, type=mujoco.mjtTexture.mjTEXTURE_2D, file=str(path.parent / data["texture"]))
            material.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = name
            material.texuniform = True
            material.texrepeat = [1 / data["size"], 1 / data["size"]]


def share_materials(scene: mujoco.MjSpec, library: MaterialLibrary) -> None:
    """Point every part that uses a placed prefab's copy of a library material, like "table1/oak", at the
    scene's own copy, and drop the prefab's copies."""

    known = set(library.names())
    copies = {material.name: material for material in scene.materials if material.name.rsplit("/", 1)[-1] in known}
    copies = {name: material for name, material in copies.items() if "/" in name}
    for geom in scene.geoms:
        if geom.material in copies:
            base = geom.material.rsplit("/", 1)[-1]
            library.add_to(scene, base)
            geom.material = base
    for material in copies.values():
        scene.delete(material)
