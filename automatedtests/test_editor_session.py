"""Tests for the editing session: environments with task layers, the preview, undo and the file actions."""

import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from scene_toolkit.editor.editor_files import PREVIEW_TASK, EditorFolders
from scene_toolkit.editor.editor_session import Document, EditorSession
from scene_toolkit.environment.environment_folder import environment_file, task_file, task_names
from scene_toolkit.layout.layout_file import Layout, load_layout
from scene_toolkit.layout.wall_edits import add_wall
from scene_toolkit.task.task_edits import move_task_item
from scene_toolkit.task.task_file import load_task

DATA = Path(__file__).parent / "data"


@pytest.fixture
def folders(tmp_path: Path) -> EditorFolders:
    """An environments folder with a copy of the test room and its task."""

    folders = EditorFolders(tmp_path / "environments", tmp_path / "preview")
    shutil.copytree(DATA / "test_room", folders.environments / "room")

    return folders


@pytest.fixture
def session(folders: EditorFolders) -> EditorSession:
    return EditorSession(folders, folders.environments / "room")


@pytest.fixture
def task_session(folders: EditorFolders) -> EditorSession:
    """A session opened on the test task, so it shows and edits that task."""

    return EditorSession(folders, folders.environments / "room" / "tasks" / "test_task.json")


def add_test_wall(session: EditorSession) -> None:
    """Commit one extra wall."""

    layout, _ = add_wall(session.layout, (1.0, 1.0), (2.0, 1.0), 0.15)
    session.commit(replace(session.document, layout=layout))


def room_walls(session: EditorSession) -> int:
    """Return how many walls the saved environment file has."""

    return len(load_layout(environment_file(session.folder)).walls)


def test_opening_an_environment_loads_all_its_tasks(session: EditorSession) -> None:
    assert list(session.document.tasks) == ["test_task"]
    assert session.shown_task is None and session.layer == "environment"


def test_opening_a_task_file_shows_and_edits_that_task(task_session: EditorSession) -> None:
    assert task_session.shown_task == "test_task"
    assert task_session.editing_task == "test_task"
    assert task_session.task.robot_start.x == 1.5


def test_commit_writes_the_preview_but_not_the_files(session: EditorSession) -> None:
    add_test_wall(session)

    assert len(load_layout(environment_file(session.folders.preview)).walls) == 5
    assert room_walls(session) == 4
    assert session.unsaved


def test_preview_holds_the_shown_task_only(session: EditorSession) -> None:
    preview_task = task_file(session.folders.preview, PREVIEW_TASK)
    assert not preview_task.exists()

    session.show_task("test_task")
    assert load_task(preview_task) == session.task

    session.show_task(None)
    assert not preview_task.exists()


def test_save_writes_the_environment_and_its_tasks(task_session: EditorSession) -> None:
    add_test_wall(task_session)
    moved = move_task_item(task_session.task, "robot", 1.0, 0.0)
    task_session.commit(task_session.document.with_task("test_task", moved))
    task_session.save()

    assert room_walls(task_session) == 5
    assert load_task(task_file(task_session.folder, "test_task")).robot_start.x == 2.5
    assert not task_session.unsaved


def test_undoing_back_to_the_saved_version_counts_as_saved(session: EditorSession) -> None:
    add_test_wall(session)
    session.undo()

    assert not session.unsaved
    session.redo()
    assert session.unsaved


def test_broken_layout_is_refused(session: EditorSession) -> None:
    broken = Layout(
        nodes=session.layout.nodes,
        walls=session.layout.walls,
        openings=[*session.layout.openings, session.layout.openings[0]],
        objects=session.layout.objects,
    )

    with pytest.raises(ValueError):
        session.commit(replace(session.document, layout=broken))

    assert not session.can_undo


def test_an_edit_that_breaks_a_task_is_refused(session: EditorSession) -> None:
    # Removing the table by hand, without the anchor upkeep, leaves the egg resting on nothing.
    layout = replace(session.layout, objects=[])

    with pytest.raises(ValueError, match="Task test_task"):
        session.commit(Document(layout, session.document.tasks))


def test_new_task_is_shown_and_edited_and_saved_on_save(session: EditorSession) -> None:
    session.new_task("fresh")

    assert session.editing_task == "fresh"
    assert (session.task.robot_start.x, session.task.robot_start.y) == (2.0, 2.5)
    assert task_names(session.folder) == ["test_task"]

    session.save()
    assert task_names(session.folder) == ["fresh", "test_task"]


def test_new_task_can_be_undone(session: EditorSession) -> None:
    session.new_task("fresh")
    session.undo()

    assert "fresh" not in session.document.tasks
    assert session.shown_task is None and session.layer == "environment"


def test_task_names_must_be_free_and_plain(session: EditorSession) -> None:
    with pytest.raises(ValueError, match="already a task"):
        session.new_task("test_task")
    with pytest.raises(ValueError, match="only use letters"):
        session.new_task("a task")


def test_renamed_and_deleted_tasks_change_files_on_save(session: EditorSession) -> None:
    session.show_task("test_task")
    session.rename_task("test_task", "easter")
    assert session.shown_task == "easter"

    session.new_task("spare")
    session.delete_task("spare")
    session.save()

    assert task_names(session.folder) == ["easter"]


def test_task_layer_needs_a_shown_task(session: EditorSession) -> None:
    with pytest.raises(ValueError, match="Pick a task"):
        session.set_layer("task")

    session.show_task("test_task")
    session.set_layer("environment")
    assert session.editing_task is None and session.task is not None


def test_broken_task_is_listed_and_the_rest_opens(folders: EditorFolders) -> None:
    task_file(folders.environments / "room", "broken").write_text('{"version": 1}')

    session = EditorSession(folders, folders.environments / "room")

    assert list(session.document.tasks) == ["test_task"]
    assert "expected task version" in session.broken_tasks["broken"]
    with pytest.raises(ValueError, match="can't be opened"):
        session.show_task("broken")

    # Saving keeps the broken file, so it can still be fixed by hand.
    session.save()
    assert task_names(session.folder) == ["broken", "test_task"]


def test_new_environment_is_one_unsaved_room(session: EditorSession) -> None:
    session.new_environment()

    assert len(session.layout.walls) == 4 and session.document.tasks == {}
    assert session.name is None and session.unsaved
    with pytest.raises(ValueError, match="Save as"):
        session.save()


def test_save_as_copies_the_environment_with_its_tasks(session: EditorSession) -> None:
    session.save_as("copy")

    assert session.name == "copy"
    assert session.folders.environment_names() == ["copy", "room"]
    assert task_names(session.folder) == ["test_task"]


def test_save_as_refuses_an_existing_name(session: EditorSession) -> None:
    with pytest.raises(ValueError, match="already exists"):
        session.save_as("room")


def test_rename_moves_the_folder_with_its_tasks(session: EditorSession) -> None:
    session.rename("flat")

    assert session.folders.environment_names() == ["flat"]
    assert task_names(session.folder) == ["test_task"]


def test_open_named_switches_environments(session: EditorSession) -> None:
    session.save_as("copy")
    session.open_named("room")

    assert session.name == "room"
    with pytest.raises(ValueError, match="no environment named"):
        session.open_named("nothing")
