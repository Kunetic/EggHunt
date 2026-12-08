"""Finds prefabs by name in one or more prefab folders.

Every prefab has its own folder, named after the prefab. Inside it is either
<name>.xml (an MJCF model) or <name>.json (a procedural prefab), plus any files they use.
The library doesn't know where a project keeps its prefabs; the project hands it the folders.
"""

from pathlib import Path

PREFAB_SUFFIXES = (".xml", ".json")


class PrefabLibrary:
    """Looks up prefab files by name, in the order the folders were given."""

    def __init__(self, folders: list[Path]) -> None:
        self.folders = folders

    def find(self, name: str) -> Path:
        """Return the file of the prefab with this name, or raise a ValueError when there is none."""

        for folder in self.folders:
            for suffix in PREFAB_SUFFIXES:
                path = folder / name / f"{name}{suffix}"
                if path.is_file():
                    return path

        raise ValueError(f"No prefab named '{name}'")

    def names(self) -> list[str]:
        """Return the names of all prefabs in the folders, sorted, each name once."""

        names = set()
        for folder in self.folders:
            for prefab_folder in folder.glob("*"):
                if any((prefab_folder / f"{prefab_folder.name}{suffix}").is_file() for suffix in PREFAB_SUFFIXES):
                    names.add(prefab_folder.name)

        return sorted(names)
