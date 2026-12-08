"""Tests for the editor server: web files, edits in layers, session actions and refused actions over real HTTP."""

import json
import shutil
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.editor.editor_files import EditorFolders
from scene_toolkit.editor.editor_server import EditorServer
from scene_toolkit.editor.editor_session import EditorSession
from scene_toolkit.editor.task_runner import TaskRunner

PROJECT = Path(__file__).parent.parent
DATA = PROJECT / "automatedtests" / "data"
RADIUS = 0.15


def start_server(tmp_path: Path, path_in_room: str, runner: TaskRunner | None = None) -> tuple[EditorServer, str]:
    """Run an editor server on a free port on a copy of the test room, opened at a path inside it."""

    folders = EditorFolders(tmp_path / "environments", tmp_path / "preview")
    shutil.copytree(DATA / "test_room", folders.environments / "test_room")
    session = EditorSession(folders, folders.environments / "test_room" / path_in_room)
    server = EditorServer(0, session, egghunt_catalog(), PROJECT / "web", "http://localhost:8080/", runner)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    return server, f"http://localhost:{server.server_address[1]}"


@pytest.fixture
def environment_url(tmp_path: Path):
    """A server editing the test room's environment layer, with no task shown."""

    server, url = start_server(tmp_path, "environment.json")
    yield url
    server.shutdown()


@pytest.fixture
def task_url(tmp_path: Path):
    """A server editing the test room's test task."""

    server, url = start_server(tmp_path, "tasks/test_task.json")
    yield url
    server.shutdown()


def post(url: str, data: dict) -> tuple[int, dict]:
    """Send a POST request and return the status and the JSON answer."""

    request = urllib.request.Request(url, json.dumps(data).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def get(url: str) -> dict:
    """Send a GET request and return the JSON answer."""

    with urllib.request.urlopen(url) as response:
        return json.loads(response.read())


def test_root_serves_the_editor_page(environment_url: str) -> None:
    with urllib.request.urlopen(f"{environment_url}/") as response:
        assert b"layout editor" in response.read()
        assert response.headers["Content-Type"] == "text/html"


def test_files_outside_the_web_folder_are_not_served(environment_url: str) -> None:
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(f"{environment_url}/../pyproject.toml")


def test_add_wall_returns_the_new_layout_and_end_node(environment_url: str) -> None:
    status, body = post(f"{environment_url}/api/add_wall", {"start": [1, 1], "end": [2, 1], "snap_radius": RADIUS})

    assert status == 200
    assert len(body["layout"]["walls"]) == 5
    assert body["result"]["end_node"] in {node["id"] for node in body["layout"]["nodes"]}
    assert body["can_undo"]


def test_refused_action_returns_the_reason_and_unchanged_layout(environment_url: str) -> None:
    status, body = post(f"{environment_url}/api/add_wall", {"start": [0, 0], "end": [4, 0], "snap_radius": RADIUS})

    assert status == 400
    assert "already a wall" in body["error"]
    assert len(body["layout"]["walls"]) == 4


def test_state_tells_the_layers(task_url: str) -> None:
    layers = get(f"{task_url}/api/layout")["layers"]

    assert layers == {"active": "task", "task": "test_task", "tasks": ["test_task"], "broken_tasks": {}}


def test_robot_start_moves_in_the_task_layer(task_url: str) -> None:
    status, body = post(f"{task_url}/api/move_item", {"id": "robot", "delta": [1.0, 0.0]})

    assert status == 200
    assert body["task"]["robot_start"]["x"] == 2.5


def test_robot_start_needs_a_shown_task(environment_url: str) -> None:
    status, body = post(f"{environment_url}/api/move_item", {"id": "robot", "delta": [1.0, 0.0]})

    assert status == 400
    assert "Pick a task" in body["error"]


def test_the_environment_is_locked_in_a_task_layer(task_url: str) -> None:
    status, body = post(f"{task_url}/api/rotate_item", {"id": "table1", "rotation": 30})
    assert status == 400
    assert "Environment layer" in body["error"]

    status, _ = post(f"{task_url}/api/add_wall", {"start": [1, 1], "end": [2, 1], "snap_radius": RADIUS})
    assert status == 400


def test_the_task_is_locked_in_the_environment_layer(task_url: str) -> None:
    post(f"{task_url}/api/set_layer", {"layer": "environment"})

    status, body = post(f"{task_url}/api/move_item", {"id": "egg1", "delta": [0.2, 0.0]})
    assert status == 400
    assert "task's layer" in body["error"]

    status, body = post(f"{task_url}/api/rotate_item", {"id": "table1", "rotation": 30.4})
    assert status == 200
    assert body["layout"]["objects"][0]["anchor"]["rotation"] == 30


def test_new_objects_go_in_the_active_layer(task_url: str) -> None:
    status, body = post(f"{task_url}/api/add_object", {"prefab": "egg", "point": [2.0, 3.7], "snap_radius": RADIUS})

    assert status == 200
    assert body["result"]["id"] == "egg2"
    assert [item["id"] for item in body["task"]["objects"]] == ["basket", "egg1", "egg2"]

    post(f"{task_url}/api/set_layer", {"layer": "environment"})
    _, body = post(f"{task_url}/api/add_object", {"prefab": "cabinet", "point": [1.0, 4.7], "snap_radius": RADIUS})
    added = next(item for item in body["layout"]["objects"] if item["id"] == body["result"]["id"])
    assert added["anchor"]["wall"] == "w3"


def test_add_object_with_an_unknown_prefab_is_refused(environment_url: str) -> None:
    status, body = post(f"{environment_url}/api/add_object", {"prefab": "sofa", "point": [1, 1], "snap_radius": RADIUS})

    assert status == 400
    assert "Unknown prefab sofa" in body["error"]


def test_state_has_the_shown_objects_with_their_outlines(task_url: str) -> None:
    objects = {item["id"]: item for item in get(f"{task_url}/api/layout")["objects"]}

    table = objects["table1"]
    assert (table["part"], table["anchor_kind"], table["tie"]) == ("layout", "floor", None)
    assert table["anchor"] == {"x": 2.0, "y": 3.5, "rotation": 0}
    assert len(table["outline"]) == 4
    assert objects["egg1"]["part"] == "task"
    assert objects["egg1"]["tie"] == [2.0, 3.5]


def test_deleting_the_table_puts_the_eggs_of_every_task_on_the_floor(environment_url: str) -> None:
    status, body = post(f"{environment_url}/api/delete", {"id": "table1"})
    assert status == 200
    assert body["layout"]["objects"] == []

    _, body = post(f"{environment_url}/api/show_task", {"name": "test_task"})
    egg = next(item for item in body["task"]["objects"] if item["id"] == "egg1")
    assert egg["anchor"] == {"x": 2.0, "y": 3.2, "rotation": 0}


def test_prefabs_lists_the_catalog(environment_url: str) -> None:
    assert {"table", "cabinet", "egg"} <= set(get(f"{environment_url}/api/prefabs")["prefabs"])


def test_files_lists_the_environments(environment_url: str) -> None:
    assert get(f"{environment_url}/api/files") == {"environments": ["test_room"]}


def test_state_tells_the_environment_and_unsaved_changes(environment_url: str) -> None:
    assert get(f"{environment_url}/api/layout")["file"] == {
        "name": "test_room",
        "unsaved": False,
        "environment_unsaved": False,
        "unsaved_tasks": [],
    }

    _, body = post(f"{environment_url}/api/add_wall", {"start": [1, 1], "end": [2, 1], "snap_radius": RADIUS})
    assert body["file"]["environment_unsaved"]

    status, body = post(f"{environment_url}/api/save", {"environment": True})
    assert status == 200
    assert not body["file"]["unsaved"]


def test_new_environment_then_save_as(environment_url: str) -> None:
    _, body = post(f"{environment_url}/api/new_environment", {})
    assert body["file"]["name"] is None and body["file"]["unsaved"]
    assert body["layers"]["tasks"] == []

    status, body = post(f"{environment_url}/api/save", {"environment": True})
    assert status == 400
    assert "Save environment as" in body["error"]

    status, body = post(f"{environment_url}/api/save_as", {"name": "fresh"})
    assert status == 200
    assert get(f"{environment_url}/api/files")["environments"] == ["fresh", "test_room"]


def test_task_actions(environment_url: str) -> None:
    _, body = post(f"{environment_url}/api/new_task", {"name": "second"})
    assert body["layers"]["active"] == "task" and body["layers"]["task"] == "second"

    _, body = post(f"{environment_url}/api/rename_task", {"name": "second", "new_name": "other"})
    assert body["layers"]["tasks"] == ["test_task", "other"]

    _, body = post(f"{environment_url}/api/delete_task", {"name": "other"})
    assert body["layers"]["tasks"] == ["test_task"]
    assert body["layers"]["task"] is None


@pytest.fixture
def runner(tmp_path: Path):
    """A task runner whose run waits a minute, so it's still going when the test looks."""

    runner = TaskRunner(lambda path: [sys.executable, "-c", "import time; time.sleep(60)", str(path)], tmp_path / "run")
    yield runner
    runner.stop()


def test_run_task_runs_the_shown_task_as_edited(tmp_path: Path, runner: TaskRunner) -> None:
    server, url = start_server(tmp_path, "tasks/test_task.json", runner)
    start_x = get(f"{url}/api/layout")["task"]["robot_start"]["x"]
    post(f"{url}/api/move_item", {"id": "robot", "delta": [1.0, 0.0]})

    status, body = post(f"{url}/api/run_task", {})
    run_file = json.loads((tmp_path / "run" / "tasks" / "test_task.json").read_text())

    assert status == 200
    assert body["run"]["running"]
    assert get(f"{url}/api/run")["running"]
    assert run_file["robot_start"]["x"] == pytest.approx(start_x + 1.0)

    status, body = post(f"{url}/api/stop_task", {})
    assert status == 200
    assert not body["run"]["running"]
    server.shutdown()


def test_run_task_needs_a_shown_task(tmp_path: Path, runner: TaskRunner) -> None:
    server, url = start_server(tmp_path, "environment.json", runner)

    status, body = post(f"{url}/api/run_task", {})

    assert status == 400
    assert "Pick a task" in body["error"]
    server.shutdown()


def test_without_a_runner_tasks_cant_be_run(task_url: str) -> None:
    status, body = post(f"{task_url}/api/run_task", {})

    assert status == 400
    assert not body["run"]["available"]


def test_volumes_are_added_in_the_active_layer_and_described(task_url: str) -> None:
    status, body = post(f"{task_url}/api/fill_slot", {"object": "table1", "slot": "top"})

    assert status == 200
    assert body["result"]["id"] == "volume1"
    assert [volume["part"] for volume in body["volumes"]] == ["task"]
    assert body["task"]["volumes"][0]["id"] == "volume1"
    assert all(item["volume"] == "volume1" for item in body["spawned"])


def test_task_volumes_are_locked_in_the_environment_layer(task_url: str) -> None:
    post(f"{task_url}/api/add_volume", {"start": [0.5, 0.5], "end": [1.5, 1.5]})
    post(f"{task_url}/api/set_layer", {"layer": "environment"})

    status, body = post(f"{task_url}/api/move_item", {"id": "volume1", "delta": [0.5, 0.0]})

    assert status == 400
    assert "switch to the task's layer" in body["error"]


def test_reseeding_can_be_undone(task_url: str) -> None:
    _, body = post(f"{task_url}/api/reseed", {})
    new_seed = body["seeds"]["task"]
    _, undone = post(f"{task_url}/api/undo", {})

    assert body["can_undo"]
    assert undone["seeds"]["task"] == 0
    assert new_seed == body["task"]["seed"]
