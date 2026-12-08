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


def move_test_robot(session: EditorSession) -> None:
    """Commit the test task with its robot moved 1 m along x."""

    moved = move_task_item(session.document.tasks["test_task"], "robot", 1.0, 0.0)
    session.commit(session.document.with_task("test_task", moved))


def saved_robot_x(session: EditorSession) -> float:
    """Return where the robot starts in the test task's file."""

    return load_task(task_file(session.folder, "test_task")).robot_start.x


def add_second_table(session: EditorSession) -> None:
    """Commit a second table in the environment, and the test task's egg moved onto it."""

    table = session.layout.objects[0]
    second = replace(table, id="table2", anchor=replace(table.anchor, x=table.anchor.x + 1.0))
    layout = replace(session.layout, objects=[*session.layout.objects, second])
    task = session.document.tasks["test_task"]
    objects = [
        replace(item, anchor=replace(item.anchor, object="table2")) if item.id == "egg1" else item
        for item in task.objects
    ]
    session.commit(Document(layout, {"test_task": replace(task, objects=objects)}))


def test_each_layer_saves_on_its_own(task_session: EditorSession) -> None:
    add_test_wall(task_session)
    move_test_robot(task_session)
    assert task_session.environment_unsaved and task_session.unsaved_tasks == ["test_task"]

    assert task_session.save(environment=False, tasks=["test_task"]) == {}
    assert saved_robot_x(task_session) == 2.5 and room_walls(task_session) == 4
    assert task_session.unsaved_tasks == [] and task_session.environment_unsaved

    assert task_session.save(environment=True, tasks=[]) == {}
    assert room_walls(task_session) == 5
    assert not task_session.unsaved


def test_saving_a_task_that_needs_the_environment_asks_first(session: EditorSession) -> None:
    add_second_table(session)

    # The egg now rests on a table only the unsaved environment has.
    assert session.save(environment=False, tasks=["test_task"]) == {"also": {"environment": True, "tasks": []}}
    assert session.unsaved_tasks == ["test_task"]

    assert session.save(environment=False, tasks=["test_task"], confirmed=True) == {}
    assert not session.unsaved


def test_saving_an_environment_that_breaks_a_task_file_asks_first(session: EditorSession) -> None:
    add_second_table(session)
    session.save(environment=True, tasks=["test_task"])

    # Moving the egg back lets the second table go, but the task file still puts the egg on it.
    task = session.document.tasks["test_task"]
    objects = [
        replace(item, anchor=replace(item.anchor, object="table1")) if item.id == "egg1" else item
        for item in task.objects
    ]
    layout = replace(session.layout, objects=session.layout.objects[:1])
    session.commit(Document(layout, {"test_task": replace(task, objects=objects)}))

    assert session.save(environment=True, tasks=[]) == {"also": {"environment": False, "tasks": ["test_task"]}}
    assert session.save(environment=True, tasks=[], confirmed=True) == {}
    assert not session.unsaved


def test_save_task_as_keeps_the_old_task_as_saved(task_session: EditorSession) -> None:
    move_test_robot(task_session)

    assert task_session.save_task_as("test_task", "variant") == {}
    assert task_session.shown_task == "variant" and task_session.layer == "task"
    assert task_names(task_session.folder) == ["test_task", "variant"]
    assert task_session.document.tasks["test_task"].robot_start.x == 1.5
    assert load_task(task_file(task_session.folder, "variant")).robot_start.x == 2.5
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


def test_new_task_is_shown_edited_and_saved_at_once(session: EditorSession) -> None:
    session.new_task("fresh")

    assert session.editing_task == "fresh"
    assert (session.task.robot_start.x, session.task.robot_start.y) == (2.0, 2.5)
    assert task_names(session.folder) == ["fresh", "test_task"]
    assert not session.unsaved


def test_undo_keeps_a_new_task(session: EditorSession) -> None:
    add_test_wall(session)
    session.new_task("fresh")
    session.undo()

    assert "fresh" in session.document.tasks and len(session.layout.walls) == 4


def test_task_names_must_be_free_and_plain(session: EditorSession) -> None:
    with pytest.raises(ValueError, match="already a task"):
        session.new_task("test_task")
    with pytest.raises(ValueError, match="only use letters"):
        session.new_task("a task")


def test_renamed_and_deleted_tasks_change_files_at_once(session: EditorSession) -> None:
    session.show_task("test_task")
    session.rename_task("test_task", "easter")
    assert session.shown_task == "easter"
    assert task_names(session.folder) == ["easter"]

    session.new_task("spare")
    session.delete_task("spare")
    assert task_names(session.folder) == ["easter"]
    assert not session.unsaved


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
    session.save(environment=True, tasks=["test_task"])
    assert task_names(session.folder) == ["broken", "test_task"]


def test_new_environment_is_one_unsaved_room(session: EditorSession) -> None:
    session.new_environment()

    assert len(session.layout.walls) == 4 and session.document.tasks == {}
    assert session.name is None and session.unsaved
    with pytest.raises(ValueError, match="Save environment as"):
        session.save(environment=True, tasks=[])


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
