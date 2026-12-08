"""Tests for reading and checking layout files."""

import json
from pathlib import Path

import pytest

from scene_toolkit.layout.layout_file import load_layout

TEST_ROOM = Path(__file__).parent / "data" / "test_room" / "environment.json"


def write_changed_room(tmp_path: Path, change: dict) -> Path:
    """Write a copy of the test room with some top-level parts replaced."""

    data = {**json.loads(TEST_ROOM.read_text()), **change}
    path = tmp_path / "room.json"
    path.write_text(json.dumps(data))

    return path


def test_test_room_loads() -> None:
    layout = load_layout(TEST_ROOM)

    assert len(layout.nodes) == 4
    assert len(layout.walls) == 4
    assert layout.wall_length(layout.walls[0]) == pytest.approx(4.0)
    assert [opening.id for opening in layout.openings_in(layout.walls[0])] == ["door1"]


def test_wall_with_unknown_node_is_rejected(tmp_path: Path) -> None:
    walls = [{"id": "w1", "start": "n1", "end": "missing", "thickness": 0.1, "height": 2.5}]
    path = write_changed_room(tmp_path, {"walls": walls, "openings": []})

    with pytest.raises(ValueError, match="unknown node"):
        load_layout(path)


def test_opening_wider_than_its_wall_is_rejected(tmp_path: Path) -> None:
    openings = [{"id": "d1", "type": "door", "wall": "w1", "offset": 3.5, "width": 0.9, "height": 2.1, "sill": 0.0}]
    path = write_changed_room(tmp_path, {"openings": openings})

    with pytest.raises(ValueError, match="doesn't fit along its wall"):
        load_layout(path)


def test_overlapping_openings_are_rejected(tmp_path: Path) -> None:
    openings = [
        {"id": "d1", "type": "door", "wall": "w1", "offset": 0.5, "width": 0.9, "height": 2.1, "sill": 0.0},
        {"id": "d2", "type": "door", "wall": "w1", "offset": 1.0, "width": 0.9, "height": 2.1, "sill": 0.0},
    ]
    path = write_changed_room(tmp_path, {"openings": openings})

    with pytest.raises(ValueError, match="overlap"):
        load_layout(path)


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    nodes = json.loads(TEST_ROOM.read_text())["nodes"] + [{"id": "w1", "x": 9.0, "y": 9.0}]
    path = write_changed_room(tmp_path, {"nodes": nodes})

    with pytest.raises(ValueError, match="Duplicate"):
        load_layout(path)
