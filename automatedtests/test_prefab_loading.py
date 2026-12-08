"""Tests for finding and loading prefabs: MJCF models and procedural prefabs with settings."""

import json
from pathlib import Path

import pytest

from scene_toolkit.prefabs.prefab_library import PrefabLibrary
from scene_toolkit.prefabs.prefab_loader import load_prefab

TABLE_BUILDER = "scene_toolkit.prefabs.builders.table:build_table"
BALL_XML = """<mujoco><worldbody>
  <body name="ball"><freejoint/><geom type="sphere" size="0.05"/></body>
</worldbody></mujoco>"""
TWO_BODIES_XML = """<mujoco><worldbody>
  <body name="a"><geom type="sphere" size="0.05"/></body>
  <body name="b"><geom type="sphere" size="0.05"/></body>
</worldbody></mujoco>"""


def write_prefab(folder: Path, name: str, suffix: str, text: str) -> Path:
    """Write a prefab file into its own folder, the way a prefab library expects it."""

    path = folder / name / f"{name}{suffix}"
    path.parent.mkdir(parents=True)
    path.write_text(text)

    return path


def table_json(size: list[float]) -> str:
    return json.dumps({"builder": TABLE_BUILDER, "params": {"size": size}})


def test_library_finds_xml_and_json_prefabs(tmp_path: Path) -> None:
    ball = write_prefab(tmp_path, "ball", ".xml", BALL_XML)
    table = write_prefab(tmp_path, "table", ".json", table_json([1.0, 0.5, 0.7]))
    library = PrefabLibrary([tmp_path])

    assert library.find("ball") == ball
    assert library.find("table") == table
    with pytest.raises(ValueError, match="No prefab named 'sofa'"):
        library.find("sofa")


def test_earlier_library_folder_wins(tmp_path: Path) -> None:
    first = write_prefab(tmp_path / "project", "ball", ".xml", BALL_XML)
    write_prefab(tmp_path / "shared", "ball", ".xml", BALL_XML)

    assert PrefabLibrary([tmp_path / "project", tmp_path / "shared"]).find("ball") == first


def test_mjcf_prefab_loads_as_written(tmp_path: Path) -> None:
    prefab = load_prefab(write_prefab(tmp_path, "ball", ".xml", BALL_XML))
    model = prefab.compile()

    assert [body.name for body in prefab.worldbody.bodies] == ["ball"]
    assert model.njnt == 1


def test_mjcf_prefab_has_no_settings(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no settings"):
        load_prefab(write_prefab(tmp_path, "ball", ".xml", BALL_XML), {"size": 1})


def test_procedural_prefab_uses_defaults_changed_by_settings(tmp_path: Path) -> None:
    path = write_prefab(tmp_path, "table", ".json", table_json([1.0, 0.5, 0.7]))

    default_top = load_prefab(path).compile().geom("top")
    changed_top = load_prefab(path, {"size": [2.0, 0.5, 0.7]}).compile().geom("top")

    assert default_top.size[0] == pytest.approx(0.5)
    assert changed_top.size[0] == pytest.approx(1.0)


def test_unknown_setting_is_refused(tmp_path: Path) -> None:
    path = write_prefab(tmp_path, "table", ".json", table_json([1.0, 0.5, 0.7]))

    with pytest.raises(ValueError, match="no settings \\['legs'\\]"):
        load_prefab(path, {"legs": 3})


def test_prefab_needs_exactly_one_top_body(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="exactly one top body"):
        load_prefab(write_prefab(tmp_path, "pair", ".xml", TWO_BODIES_XML))
