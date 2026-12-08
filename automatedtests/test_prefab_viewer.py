"""Tests for the prefab viewer's scene: one prefab on a floor, and the files to watch for changes."""

from pathlib import Path

from egghunt.project_folders import PREFAB_FOLDER
from scene_toolkit.prefabs.prefab_studio_plugin import (
    build_prefab_scene,
    prefab_source_files,
)

TABLE = PREFAB_FOLDER / "table" / "table.json"


def test_prefab_stands_alone_on_a_floor() -> None:
    model = build_prefab_scene(TABLE).compile()

    assert model.geom("floor").id >= 0
    assert model.geom("table/top").id >= 0


def test_procedural_prefab_watches_its_file_and_its_builder() -> None:
    files = prefab_source_files(TABLE)

    assert TABLE in files
    assert any(file.name == "table.py" and file.parent.name == "builders" for file in files)
    assert all(isinstance(file, Path) and file.is_file() for file in files)
