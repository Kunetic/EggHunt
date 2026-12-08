"""A small local web server for the layout editor.

It serves the editor's web files and answers the editor's requests.
The browser sends one request per finished action, such as "add a wall from here to there".
The server applies it to the editor session and sends the whole new layout (and task) back,
with where every object ended up, since only Python knows the prefabs' shapes.
All geometry rules live in Python; the browser only draws and sends actions.
"""

import json
import mimetypes
from collections.abc import Callable
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from scene_toolkit.editor import object_edits
from scene_toolkit.editor.editor_files import LAYOUT_KIND, TASK_KIND
from scene_toolkit.editor.editor_session import Document, EditorSession
from scene_toolkit.layout.item_edits import add_opening, delete_item, move_opening, resize_opening
from scene_toolkit.layout.layout_file import Layout, layout_to_dict
from scene_toolkit.layout.property_edits import set_properties
from scene_toolkit.layout.wall_edits import add_wall, move_node, move_wall
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.task.task_edits import TASK_ITEM_IDS, move_task_item, rotate_task_item, set_task_properties
from scene_toolkit.task.task_file import Task, task_to_dict

# Each edit takes the current document, the request's parameters and the prefab catalog,
# and returns the new document plus any extra result the editor needs.
Edit = Callable[[Document, dict, PrefabCatalog], tuple[Document, dict]]

# A change of one item, whichever kind it is: (document, params, catalog) -> document.
ItemChange = Callable[[Document, dict, PrefabCatalog], Document]


def layout_edit(change: Callable[[Layout, dict], Layout]) -> Edit:
    """Turn a change of the layout into an edit of the document."""

    return lambda document, params, catalog: (replace(document, layout=change(document.layout, params)), {})


def item_edit(
    change_layout: Callable[[Layout, dict], Layout] | None,
    change_object: ItemChange,
    change_task: Callable[[Task, dict], Task],
) -> Edit:
    """Make an edit of one item by id, sent to the right place by what the id belongs to.

    The robot's start changes in the task, an object wherever it lives, and anything else in the layout.
    Without a layout change, ids of walls and such are refused as unknown objects.
    """

    def edit(document: Document, params: dict, catalog: PrefabCatalog) -> tuple[Document, dict]:
        item_id = params["id"]
        if item_id in TASK_ITEM_IDS:
            if document.task is None:
                raise ValueError("Open a task file to edit the robot's start")
            return replace(document, task=change_task(document.task, params)), {}

        if object_edits.object_part(document, item_id) or change_layout is None:
            return change_object(document, params, catalog), {}

        return replace(document, layout=change_layout(document.layout, params)), {}

    return edit


def edit_add_wall(document: Document, params: dict, catalog: PrefabCatalog) -> tuple[Document, dict]:
    """Add a wall; the end node is returned so the editor can keep drawing from it."""

    layout, end_node = add_wall(document.layout, tuple(params["start"]), tuple(params["end"]), params["snap_radius"])

    return replace(document, layout=layout), {"end_node": end_node}


def edit_add_object(document: Document, params: dict, catalog: PrefabCatalog) -> tuple[Document, dict]:
    """Put down a new object in the layout or the task; its id is returned so the editor can select it."""

    point = tuple(params["point"])
    part = params.get("part", object_edits.LAYOUT_PART)
    document, object_id = object_edits.add_object(
        document, catalog, params["prefab"], point, params["snap_radius"], part
    )

    return document, {"id": object_id}


def refuse_deleting_task_item(task: Task, params: dict) -> Task:
    """Refuse deleting the robot's start: every task has one."""

    raise ValueError("The robot's start can't be deleted")


EDITS: dict[str, Edit] = {
    "add_wall": edit_add_wall,
    "move_node": layout_edit(lambda layout, p: move_node(layout, p["node"], *p["point"], p["snap_radius"])),
    "move_wall": layout_edit(lambda layout, p: move_wall(layout, p["wall"], *p["delta"])),
    "add_opening": layout_edit(lambda layout, p: add_opening(layout, p["type"], *p["point"], p["snap_radius"])),
    "move_opening": layout_edit(lambda layout, p: move_opening(layout, p["id"], p["offset"])),
    "resize_opening": layout_edit(lambda layout, p: resize_opening(layout, p["id"], p["near"], p["far"])),
    "add_object": edit_add_object,
    "move_item": item_edit(
        None,
        lambda document, p, catalog: object_edits.move_object(
            document, catalog, p["id"], tuple(p["delta"]), p.get("snap_radius", 0.0)
        ),
        lambda task, p: move_task_item(task, p["id"], *p["delta"]),
    ),
    "rotate_item": item_edit(
        None,
        lambda document, p, catalog: object_edits.rotate_object(document, p["id"], p["rotation"]),
        lambda task, p: rotate_task_item(task, p["id"], p["rotation"]),
    ),
    "set_properties": item_edit(
        lambda layout, p: set_properties(layout, p["id"], p["values"]),
        lambda document, p, catalog: object_edits.set_object_properties(document, catalog, p["id"], p["values"]),
        lambda task, p: set_task_properties(task, p["id"], p["values"]),
    ),
    "delete": item_edit(
        lambda layout, p: delete_item(layout, p["id"]),
        lambda document, p, catalog: object_edits.delete_object(document, p["id"]),
        refuse_deleting_task_item,
    ),
}


# File actions work on the session itself, not on one document: (session, params) -> result for the editor.
FileAction = Callable[[EditorSession, dict], dict]


def no_result(action: Callable[[EditorSession, dict], None]) -> FileAction:
    """Turn a file action that returns nothing into one that returns an empty result."""

    def run(session: EditorSession, params: dict) -> dict:
        action(session, params)
        return {}

    return run


def renamed(session: EditorSession, params: dict) -> dict:
    """Rename the open file; the tasks changed to use a renamed layout are returned, to tell the user."""

    return {"changed_tasks": session.rename(params["name"])}


FILE_ACTIONS: dict[str, FileAction] = {
    "new_layout": no_result(lambda session, p: session.new_layout()),
    "new_task": no_result(lambda session, p: session.new_task()),
    "open": no_result(lambda session, p: session.open_named(p["kind"], p["name"])),
    "save": no_result(lambda session, p: session.save()),
    "save_as": no_result(lambda session, p: session.save_as(p["name"])),
    "rename": renamed,
}


class EditorServer(HTTPServer):
    """The HTTP server, holding what every request needs."""

    def __init__(
        self, port: int, session: EditorSession, catalog: PrefabCatalog, web_root: Path, studio_url: str
    ) -> None:
        super().__init__(("localhost", port), EditorRequestHandler)
        self.session = session
        self.catalog = catalog
        self.web_root = web_root.resolve()
        self.studio_url = studio_url


class EditorRequestHandler(BaseHTTPRequestHandler):
    """Answers one request from the editor page."""

    server: EditorServer

    def do_GET(self) -> None:
        """Send the editor's state, its settings, or one of its web files."""

        if self.path == "/api/layout":
            self.send_json(200, self.session_state())
        elif self.path == "/api/config":
            self.send_json(200, {"studio_url": self.server.studio_url})
        elif self.path == "/api/prefabs":
            self.send_json(200, {"prefabs": self.server.catalog.names()})
        elif self.path == "/api/files":
            folders = self.server.session.folders
            self.send_json(200, {"layouts": folders.names(LAYOUT_KIND), "tasks": folders.names(TASK_KIND)})
        else:
            self.send_web_file()

    def do_POST(self) -> None:
        """Apply undo, redo, a file action or an edit, and send back the new state."""

        name = self.path.removeprefix("/api/")
        session = self.server.session

        if name == "undo":
            session.undo()
            self.send_json(200, self.session_state())
        elif name == "redo":
            session.redo()
            self.send_json(200, self.session_state())
        elif name in FILE_ACTIONS:
            self.apply_file_action(FILE_ACTIONS[name])
        elif name in EDITS:
            self.apply_edit(EDITS[name])
        else:
            self.send_json(404, {"error": f"Unknown action {name}"})

    def read_params(self) -> dict:
        """Read the request's JSON parameters."""

        length = int(self.headers.get("Content-Length", 0))

        return json.loads(self.rfile.read(length) or b"{}")

    def apply_file_action(self, action: FileAction) -> None:
        """Run a file action, like Save; a refused one sends the reason back with the unchanged state."""

        try:
            result = action(self.server.session, self.read_params())
        except (ValueError, KeyError, TypeError, OSError) as error:
            self.send_json(400, {**self.session_state(), "error": str(error)})
            return

        self.send_json(200, {**self.session_state(), "result": result})

    def apply_edit(self, edit: Edit) -> None:
        """Run an edit on the current document, keep its anchors valid, and commit it.

        A refused edit leaves everything unchanged and sends the reason back.
        """

        params = self.read_params()
        before = self.server.session.document
        catalog = self.server.catalog

        try:
            document, result = edit(before, params, catalog)
            self.server.session.commit(object_edits.keep_anchors(before, document, catalog))
        except (ValueError, KeyError, TypeError) as error:
            self.send_json(400, {**self.session_state(), "error": str(error)})
            return

        self.send_json(200, {**self.session_state(), "result": result})

    def session_state(self) -> dict:
        """Return the current layout and task, where their objects stand, the open file,
        and whether undo and redo are possible.

        The task is None when only a layout is open. The file's name is None until it's saved.
        """

        session = self.server.session
        task = task_to_dict(session.task, session.task_path or session.folders.preview_main) if session.task else None

        return {
            "layout": layout_to_dict(session.layout),
            "task": task,
            "objects": object_edits.describe_objects(session.document, self.server.catalog),
            "file": {
                "kind": session.kind,
                "name": session.path.stem if session.path else None,
                "unsaved": session.unsaved,
            },
            "can_undo": session.can_undo,
            "can_redo": session.can_redo,
        }

    def send_web_file(self) -> None:
        """Send a file from the web folder; the root address is the layout editor page."""

        relative = "layout_editor/index.html" if self.path == "/" else self.path.split("?")[0].lstrip("/")
        path = (self.server.web_root / relative).resolve()

        # Only files inside the web folder may be sent.
        if not path.is_relative_to(self.server.web_root) or not path.is_file():
            self.send_json(404, {"error": f"Not found: {self.path}"})
            return

        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_body(200, path.read_bytes(), content_type)

    def send_json(self, status: int, data: dict) -> None:
        """Send data as JSON."""

        self.send_body(status, json.dumps(data).encode(), "application/json")

    def send_body(self, status: int, body: bytes, content_type: str) -> None:
        """Send a response.

        No cross-origin isolation headers are sent: with them, browsers refuse
        to show MuJoCo Studio's 3D view inside the editor page.
        """

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        """Keep the terminal quiet; Studio prints its own messages there."""
