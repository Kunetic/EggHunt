"""Tests for the editing session: committing to the preview, undo and redo, and the file actions."""

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from scene_toolkit.editor.editor_files import EditorFolders
from scene_toolkit.editor.editor_session import Document, EditorSession
from scene_toolkit.layout.layout_file import Layout, load_layout
from scene_toolkit.layout.wall_edits import add_wall
from scene_toolkit.task.task_edits import move_task_item
from scene_toolkit.task.task_file import load_task, save_task

DATA = Path(__file__).parent / "data"


@pytest.fixture
def folders(tmp_path: Path) -> EditorFolders:
    """Folders with a copy of the test room and of the test task that uses it."""

    folders = EditorFolders(tmp_path / "layouts", tmp_path / "tasks", tmp_path / "preview")
    folders.layouts.mkdir()
    folders.tasks.mkdir()
    shutil.copy(DATA / "test_room.json", folders.layouts / "room.json")
    task = load_task(DATA / "test_task.json")
    save_task(replace(task, layout_path=folders.layouts / "room.json"), folders.tasks / "hunt.json")

    return folders


@pytest.fixture
def session(folders: EditorFolders) -> EditorSession:
    return EditorSession(folders, folders.layouts / "room.json")


@pytest.fixture
def task_session(folders: EditorFolders) -> EditorSession:
    return EditorSession(folders, folders.tasks / "hunt.json")


def add_test_wall(session: EditorSession) -> None:
    """Commit one extra wall."""

    layout, _ = add_wall(session.layout, (1.0, 1.0), (2.0, 1.0), 0.15)
    session.commit(Document(layout, session.task))


def test_commit_writes_the_preview_but_not_the_file(session: EditorSession) -> None:
    add_test_wall(session)

    assert len(load_layout(session.folders.preview_main).walls) == 5
    assert len(load_layout(session.layout_path).walls) == 4
    assert session.unsaved


def test_save_writes_the_file(session: EditorSession) -> None:
    add_test_wall(session)
    session.save()

    assert len(load_layout(session.layout_path).walls) == 5
    assert not session.unsaved


def test_undoing_back_to_the_saved_version_counts_as_saved(session: EditorSession) -> None:
    add_test_wall(session)
    session.undo()

    assert len(load_layout(session.folders.preview_main).walls) == 4
    assert not session.unsaved

    session.redo()
    assert len(session.layout.walls) == 5
    assert session.unsaved


def test_new_edit_after_undo_drops_the_undone_version(session: EditorSession) -> None:
    add_test_wall(session)
    session.undo()
    add_test_wall(session)

    assert not session.can_redo
    assert len(session.history) == 2


def test_broken_layout_is_refused(session: EditorSession) -> None:
    broken = Layout(
        nodes=session.layout.nodes,
        walls=session.layout.walls,
        openings=[*session.layout.openings, session.layout.openings[0]],
        objects=session.layout.objects,
    )

    with pytest.raises(ValueError):
        session.commit(Document(broken, None))

    assert not session.can_undo


def test_task_file_opens_its_layout_too(task_session: EditorSession) -> None:
    assert task_session.layout_path.name == "room.json"
    assert len(task_session.layout.walls) == 4
    assert task_session.task.robot_start.x == 1.5


def test_task_preview_points_to_the_layout_preview(task_session: EditorSession) -> None:
    add_test_wall(task_session)

    preview = load_task(task_session.folders.preview_main)
    assert preview.layout_path == task_session.folders.preview_layout
    assert len(load_layout(preview.layout_path).walls) == 5


def test_saving_a_task_writes_the_task_and_its_layout(task_session: EditorSession) -> None:
    add_test_wall(task_session)
    moved = move_task_item(task_session.task, "robot", 1.0, 0.0)
    task_session.commit(Document(task_session.layout, moved))
    task_session.save()

    assert load_task(task_session.task_path).robot_start.x == 2.5
    assert load_task(task_session.task_path).layout_path.name == "room.json"
    assert len(load_layout(task_session.layout_path).walls) == 5


def test_new_layout_is_one_unsaved_room(session: EditorSession) -> None:
    add_test_wall(session)
    session.new_layout()

    assert len(session.layout.walls) == 4
    assert session.path is None and session.unsaved
    assert not session.can_undo
    with pytest.raises(ValueError, match="Save as"):
        session.save()


def test_save_as_puts_a_new_layout_in_the_layouts_folder(session: EditorSession) -> None:
    session.new_layout()
    session.save_as("kitchen")

    assert session.layout_path == session.folders.layouts / "kitchen.json"
    assert session.folders.names("layout") == ["kitchen", "room"]
    assert not session.unsaved


def test_save_as_refuses_an_existing_name_and_odd_names(session: EditorSession) -> None:
    with pytest.raises(ValueError, match="already exists"):
        session.save_as("room")
    with pytest.raises(ValueError, match="only use letters"):
        session.save_as("../escape")


def test_save_as_on_a_task_keeps_its_layout(task_session: EditorSession) -> None:
    task_session.save_as("hunt2")

    assert task_session.task_path.name == "hunt2.json"
    assert load_task(task_session.task_path).layout_path.name == "room.json"


def test_new_task_uses_the_open_layout(session: EditorSession) -> None:
    session.new_task()

    assert session.kind == "task"
    assert session.task.layout_path == session.layout_path
    assert (session.task.robot_start.x, session.task.robot_start.y) == (2.0, 2.5)
    session.save_as("fresh")
    assert load_task(session.task_path).objects == []


def test_new_task_needs_a_saved_layout(session: EditorSession) -> None:
    session.new_layout()

    with pytest.raises(ValueError, match="Save the layout"):
        session.new_task()


def test_open_named_switches_files(session: EditorSession) -> None:
    session.open_named("task", "hunt")

    assert session.kind == "task"
    assert session.task_path.name == "hunt.json"
    with pytest.raises(ValueError, match="no layout named"):
        session.open_named("layout", "nothing")


def test_renaming_a_layout_updates_the_tasks_that_use_it(session: EditorSession) -> None:
    changed = session.rename("flat")

    assert changed == ["hunt"]
    assert session.layout_path.name == "flat.json"
    assert not (session.folders.layouts / "room.json").exists()
    assert json.loads((session.folders.tasks / "hunt.json").read_text())["layout"] == "../layouts/flat.json"


def test_renaming_a_task_renames_only_its_file(task_session: EditorSession) -> None:
    assert task_session.rename("easter") == []

    assert task_session.task_path.name == "easter.json"
    assert task_session.folders.names("task") == ["easter"]
