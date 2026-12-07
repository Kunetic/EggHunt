"""Tests for the editor server: web files, actions and refused actions over real HTTP."""

import json
import shutil
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from egghunt.editor.editor_server import EditorServer
from egghunt.editor.layout_session import LayoutSession

PROJECT = Path(__file__).parent.parent
TEST_ROOM = PROJECT / "automatedtests" / "data" / "test_room.json"


@pytest.fixture
def base_url(tmp_path: Path):
    """Run an editor server on a free port with a copy of the test room."""

    path = tmp_path / "room.json"
    shutil.copy(TEST_ROOM, path)
    server = EditorServer(0, LayoutSession(path), PROJECT / "web", "http://localhost:8080/")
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


def test_move_item_shifts_the_robot_start(base_url: str) -> None:
    status, body = post(f"{base_url}/api/move_item", {"id": "robot", "delta": [1.0, 0.0]})

    assert status == 200
    assert body["layout"]["robot_start"]["x"] == 2.5


def test_rotate_item_turns_the_table(base_url: str) -> None:
    status, body = post(f"{base_url}/api/rotate_item", {"id": "table1", "rotation": 30.4})

    assert status == 200
    assert body["layout"]["furniture"][0]["rotation"] == 30


def test_refused_action_returns_the_reason_and_unchanged_layout(base_url: str) -> None:
    status, body = post(f"{base_url}/api/add_wall", {"start": [0, 0], "end": [4, 0], "snap_radius": 0.15})

    assert status == 400
    assert "already a wall" in body["error"]
    assert len(body["layout"]["walls"]) == 4
