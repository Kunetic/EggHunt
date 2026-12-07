"""Tests for the editing session: committing, saving, undo and redo."""

import shutil
from pathlib import Path

import pytest

from egghunt.editor.layout_session import LayoutSession
from egghunt.layout.layout_file import load_layout
from egghunt.layout.wall_edits import add_wall

TEST_ROOM = Path(__file__).parent.parent / "data" / "layouts" / "test_room.json"


@pytest.fixture
def session(tmp_path: Path) -> LayoutSession:
    """Start a session on a copy of the test room."""

    path = tmp_path / "room.json"
    shutil.copy(TEST_ROOM, path)

    return LayoutSession(path)


def add_test_wall(session: LayoutSession) -> None:
    """Commit one extra wall."""

    layout, _ = add_wall(session.layout, (1.0, 1.0), (2.0, 1.0), 0.15)
    session.commit(layout)


def test_commit_saves_the_file(session: LayoutSession) -> None:
    add_test_wall(session)

    assert len(load_layout(session.path).walls) == 5
    assert session.can_undo and not session.can_redo


def test_undo_and_redo_restore_and_save_versions(session: LayoutSession) -> None:
    add_test_wall(session)

    session.undo()
    assert len(session.layout.walls) == 4
    assert len(load_layout(session.path).walls) == 4

    session.redo()
    assert len(session.layout.walls) == 5
    assert len(load_layout(session.path).walls) == 5


def test_new_edit_after_undo_drops_the_undone_version(session: LayoutSession) -> None:
    add_test_wall(session)
    session.undo()
    add_test_wall(session)

    assert not session.can_redo
    assert len(session.history) == 2


def test_broken_layout_is_refused_and_not_saved(session: LayoutSession) -> None:
    broken = session.layout.__class__(
        nodes=session.layout.nodes,
        walls=session.layout.walls,
        openings=[*session.layout.openings, session.layout.openings[0]],
        furniture=session.layout.furniture,
        robot_start=session.layout.robot_start,
    )

    with pytest.raises(ValueError):
        session.commit(broken)

    assert len(load_layout(session.path).openings) == 2
    assert not session.can_undo
