"""Tests for the editor server: web files, actions and refused actions over real HTTP."""

import json
import shutil
import threading
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

import pytest

from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.editor.editor_files import EditorFolders
from scene_toolkit.editor.editor_server import EditorServer
from scene_toolkit.editor.editor_session import EditorSession
from scene_toolkit.task.task_file import load_task, save_task

PROJECT = Path(__file__).parent.parent
DATA = PROJECT / "automatedtests" / "data"


@pytest.fixture(params=["task", "layout"])
def base_url(request, tmp_path: Path):
    """Run an editor server on a free port with a copy of the test task, or of the test room only."""

    folders = EditorFolders(tmp_path / "layouts", tmp_path / "tasks", tmp_path / "preview")
    folders.layouts.mkdir()
    folders.tasks.mkdir()
    shutil.copy(DATA / "test_room.json", folders.layouts / "test_room.json")
    task = load_task(DATA / "test_task.json")
    save_task(replace(task, layout_path=folders.layouts / "test_room.json"), folders.tasks / "test_task.json")
    path = folders.tasks / "test_task.json" if request.param == "task" else folders.layouts / "test_room.json"
    session = EditorSession(folders, path)
    server = EditorServer(0, session, egghunt_catalog(), PROJECT / "web", "http://localhost:8080/")
    threading.Thread(target=server.serve_forever, daemon=True).start()

    yield f"http://localhost:{server.server_address[1]}"

    server.shutdown()


def post(url: str, data: dict) -> tuple[int, dict]:
    """Send a POST request and return the status and the JSON answer."""

    request = urllib.request.Request(url, json.dumps(data).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_root_serves_the_editor_page(base_url: str) -> None:
    with urllib.request.urlopen(f"{base_url}/") as response:
        assert b"layout editor" in response.read()
        assert response.headers["Content-Type"] == "text/html"


def test_files_outside_the_web_folder_are_not_served(base_url: str) -> None:
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(f"{base_url}/../pyproject.toml")


def test_add_wall_returns_the_new_layout_and_end_node(base_url: str) -> None:
    status, body = post(f"{base_url}/api/add_wall", {"start": [1, 1], "end": [2, 1], "snap_radius": 0.15})

    assert status == 200
    assert len(body["layout"]["walls"]) == 5
    assert body["result"]["end_node"] in {node["id"] for node in body["layout"]["nodes"]}
    assert body["can_undo"]


def test_move_item_shifts_the_robot_start_in_the_task(base_url: str) -> None:
    status, body = post(f"{base_url}/api/move_item", {"id": "robot", "delta": [1.0, 0.0]})

    if base_url_has_task(base_url):
        assert status == 200
        assert body["task"]["robot_start"]["x"] == 2.5
        assert "robot_start" not in body["layout"]
    else:
        assert status == 400
        assert "Open a task file" in body["error"]


def base_url_has_task(base_url: str) -> bool:
    """Tell whether the server under test has a task open."""

    with urllib.request.urlopen(f"{base_url}/api/layout") as response:
        return json.loads(response.read())["task"] is not None


def test_rotate_item_turns_the_table(base_url: str) -> None:
    status, body = post(f"{base_url}/api/rotate_item", {"id": "table1", "rotation": 30.4})

    assert status == 200
    assert body["layout"]["objects"][0]["anchor"]["rotation"] == 30


def test_refused_action_returns_the_reason_and_unchanged_layout(base_url: str) -> None:
    status, body = post(f"{base_url}/api/add_wall", {"start": [0, 0], "end": [4, 0], "snap_radius": 0.15})

    assert status == 400
    assert "already a wall" in body["error"]
    assert len(body["layout"]["walls"]) == 4


def test_prefabs_lists_the_catalog(base_url: str) -> None:
    with urllib.request.urlopen(f"{base_url}/api/prefabs") as response:
        prefabs = json.loads(response.read())["prefabs"]

    assert {"table", "cabinet", "egg"} <= set(prefabs)


def test_state_has_every_object_with_its_outline(base_url: str) -> None:
    with urllib.request.urlopen(f"{base_url}/api/layout") as response:
        objects = {item["id"]: item for item in json.loads(response.read())["objects"]}

    table = objects["table1"]
    assert table["part"] == "layout"
    assert table["anchor_kind"] == "floor"
    assert table["anchor"] == {"x": 2.0, "y": 3.5, "rotation": 0}
    assert table["tie"] is None
    assert len(table["outline"]) == 4
    if base_url_has_task(base_url):
        assert objects["egg1"]["part"] == "task"
        assert objects["egg1"]["tie"] == [2.0, 3.5]


def test_add_object_puts_a_cabinet_against_a_wall(base_url: str) -> None:
    # The cabinet's back is 0.225 m behind its origin; w3 runs along y = 5 with its face at 4.95.
    status, body = post(f"{base_url}/api/add_object", {"prefab": "cabinet", "point": [1.0, 4.7], "snap_radius": 0.15})

    assert status == 200
    added = next(item for item in body["layout"]["objects"] if item["id"] == body["result"]["id"])
    assert added["anchor"]["wall"] == "w3"


def test_add_object_with_an_unknown_prefab_is_refused(base_url: str) -> None:
    status, body = post(f"{base_url}/api/add_object", {"prefab": "sofa", "point": [1, 1], "snap_radius": 0.15})

    assert status == 400
    assert "Unknown prefab sofa" in body["error"]


def test_deleting_the_table_leaves_the_egg_on_the_floor(base_url: str) -> None:
    status, body = post(f"{base_url}/api/delete", {"id": "table1"})

    assert status == 200
    assert body["layout"]["objects"] == []
    if body["task"]:
        egg = next(item for item in body["task"]["objects"] if item["id"] == "egg1")
        assert egg["anchor"] == {"x": 2.0, "y": 3.2, "rotation": 0}


def get(url: str) -> dict:
    """Send a GET request and return the JSON answer."""

    with urllib.request.urlopen(url) as response:
        return json.loads(response.read())


def test_files_lists_layouts_and_tasks(base_url: str) -> None:
    assert get(f"{base_url}/api/files") == {"layouts": ["test_room"], "tasks": ["test_task"]}


def test_state_tells_the_open_file_and_unsaved_changes(base_url: str) -> None:
    file = get(f"{base_url}/api/layout")["file"]
    assert not file["unsaved"]
    assert file["name"] in {"test_room", "test_task"}

    _, body = post(f"{base_url}/api/add_wall", {"start": [1, 1], "end": [2, 1], "snap_radius": 0.15})
    assert body["file"]["unsaved"]

    status, body = post(f"{base_url}/api/save", {})
    assert status == 200
    assert not body["file"]["unsaved"]


def test_new_layout_then_save_as(base_url: str) -> None:
    _, body = post(f"{base_url}/api/new_layout", {})
    assert body["file"] == {"kind": "layout", "name": None, "unsaved": True}
    assert body["task"] is None

    status, body = post(f"{base_url}/api/save", {})
    assert status == 400
    assert "Save as" in body["error"]

    status, body = post(f"{base_url}/api/save_as", {"name": "fresh"})
    assert status == 200
    assert body["file"]["name"] == "fresh"
    assert "fresh" in get(f"{base_url}/api/files")["layouts"]


def test_open_loads_another_file(base_url: str) -> None:
    status, body = post(f"{base_url}/api/open", {"kind": "task", "name": "test_task"})

    assert status == 200
    assert body["file"]["kind"] == "task"
    assert body["task"]["robot_start"]["x"] == 1.5
