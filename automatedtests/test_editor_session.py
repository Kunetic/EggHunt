"""Tests for the editing session: committing, saving, undo and redo."""

import shutil
from pathlib import Path

import pytest

from scene_toolkit.editor.editor_session import Document, EditorSession
from scene_toolkit.layout.layout_file import Layout, load_layout
from scene_toolkit.layout.wall_edits import add_wall
from scene_toolkit.task.task_edits import move_task_item
from scene_toolkit.task.task_file import load_task

DATA = Path(__file__).parent / "data"
TEST_ROOM = DATA / "test_room.json"


@pytest.fixture
def session(tmp_path: Path) -> EditorSession:
    """Start a session on a copy of the test room."""

    path = tmp_path / "room.json"
    shutil.copy(TEST_ROOM, path)

    return EditorSession(path)


@pytest.fixture
def task_session(tmp_path: Path) -> EditorSession:
    """Start a session on a copy of the test task, which brings the test room along."""

    shutil.copy(TEST_ROOM, tmp_path / "test_room.json")
    shutil.copy(DATA / "test_task.json", tmp_path / "task.json")

    return EditorSession(tmp_path / "task.json")


def add_test_wall(session: EditorSession) -> None:
    """Commit one extra wall."""

    layout, _ = add_wall(session.layout, (1.0, 1.0), (2.0, 1.0), 0.15)
    session.commit(Document(layout, session.task))


def test_commit_saves_the_file(session: EditorSession) -> None:
    add_test_wall(session)

    assert len(load_layout(session.layout_path).walls) == 5
    assert session.can_undo and not session.can_redo


def test_undo_and_redo_restore_and_save_versions(session: EditorSession) -> None:
    add_test_wall(session)

    session.undo()
    assert len(session.layout.walls) == 4
    assert len(load_layout(session.layout_path).walls) == 4

    session.redo()
    assert len(session.layout.walls) == 5
    assert len(load_layout(session.layout_path).walls) == 5


def test_new_edit_after_undo_drops_the_undone_version(session: EditorSession) -> None:
    add_test_wall(session)
    session.undo()
    add_test_wall(session)

    assert not session.can_redo
    assert len(session.history) == 2


def test_broken_layout_is_refused_and_not_saved(session: EditorSession) -> None:
    broken = Layout(
        nodes=session.layout.nodes,
        walls=session.layout.walls,
        openings=[*session.layout.openings, session.layout.openings[0]],
        objects=session.layout.objects,
    )

    with pytest.raises(ValueError):
        session.commit(Document(broken, None))

    assert len(load_layout(session.layout_path).openings) == 2
    assert not session.can_undo


def test_task_file_opens_its_layout_too(task_session: EditorSession) -> None:
    assert task_session.layout_path.name == "test_room.json"
    assert len(task_session.layout.walls) == 4
    assert task_session.task.robot_start.x == 1.5


def test_task_edit_is_saved_to_the_task_file_and_can_be_undone(task_session: EditorSession) -> None:
    moved = move_task_item(task_session.task, "robot", 1.0, 0.0)
    task_session.commit(Document(task_session.layout, moved))
    assert load_task(task_session.task_path).robot_start.x == 2.5

    task_session.undo()
    assert load_task(task_session.task_path).robot_start.x == 1.5
