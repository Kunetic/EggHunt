"""A small local web server for the layout editor.

It serves the editor's web files and answers the editor's requests.
The browser sends one request per finished action, such as "add a wall from here to there".
The server applies it to the layout session and sends the whole new layout back.
All geometry rules live in Python; the browser only draws and sends actions.
"""

import json
import mimetypes
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from egghunt.editor.layout_session import LayoutSession
from egghunt.layout.item_edits import add_opening, delete_item, move_item, move_opening, resize_opening, rotate_item
from egghunt.layout.layout_file import Layout, layout_to_dict
from egghunt.layout.property_edits import set_properties
from egghunt.layout.wall_edits import add_wall, move_node, move_wall

# Each edit takes the current layout and the request's parameters,
# and returns the new layout plus any extra result the editor needs.
Edit = Callable[[Layout, dict], tuple[Layout, dict]]


def edit_add_wall(layout: Layout, params: dict) -> tuple[Layout, dict]:
    """Add a wall; the end node is returned so the editor can keep drawing from it."""

    layout, end_node = add_wall(layout, tuple(params["start"]), tuple(params["end"]), params["snap_radius"])

    return layout, {"end_node": end_node}


def edit_move_node(layout: Layout, params: dict) -> tuple[Layout, dict]:
    """Move a node to a point."""

    return move_node(layout, params["node"], *params["point"], params["snap_radius"]), {}


def edit_move_wall(layout: Layout, params: dict) -> tuple[Layout, dict]:
    """Shift a wall by a distance."""

    return move_wall(layout, params["wall"], *params["delta"]), {}


def edit_add_opening(layout: Layout, params: dict) -> tuple[Layout, dict]:
    """Put a door or window in the wall at a point."""

    return add_opening(layout, params["type"], *params["point"], params["snap_radius"]), {}


def edit_move_opening(layout: Layout, params: dict) -> tuple[Layout, dict]:
    """Slide a door or window along its wall."""

    return move_opening(layout, params["id"], params["offset"]), {}


def edit_resize_opening(layout: Layout, params: dict) -> tuple[Layout, dict]:
    """Set where a door or window starts and ends along its wall."""

    return resize_opening(layout, params["id"], params["near"], params["far"]), {}


def edit_move_item(layout: Layout, params: dict) -> tuple[Layout, dict]:
    """Shift a piece of furniture or the robot's start spot by a distance."""

    return move_item(layout, params["id"], *params["delta"]), {}


def edit_rotate_item(layout: Layout, params: dict) -> tuple[Layout, dict]:
    """Turn a piece of furniture or the robot's start spot to an angle."""

    return rotate_item(layout, params["id"], params["rotation"]), {}


def edit_set_properties(layout: Layout, params: dict) -> tuple[Layout, dict]:
    """Change some fields of one item."""

    return set_properties(layout, params["id"], params["values"]), {}


def edit_delete(layout: Layout, params: dict) -> tuple[Layout, dict]:
    """Delete any item by its id."""

    return delete_item(layout, params["id"]), {}


EDITS: dict[str, Edit] = {
    "add_wall": edit_add_wall,
    "move_node": edit_move_node,
    "move_wall": edit_move_wall,
    "add_opening": edit_add_opening,
    "move_opening": edit_move_opening,
    "resize_opening": edit_resize_opening,
    "move_item": edit_move_item,
    "rotate_item": edit_rotate_item,
    "set_properties": edit_set_properties,
    "delete": edit_delete,
}


class EditorServer(HTTPServer):
    """The HTTP server, holding what every request needs."""

    def __init__(self, port: int, session: LayoutSession, web_root: Path, studio_url: str) -> None:
        super().__init__(("localhost", port), EditorRequestHandler)
        self.session = session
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
        else:
            self.send_web_file()

    def do_POST(self) -> None:
        """Apply undo, redo or an edit, and send back the new state."""

        name = self.path.removeprefix("/api/")
        session = self.server.session

        if name == "undo":
            session.undo()
            self.send_json(200, self.session_state())
        elif name == "redo":
            session.redo()
            self.send_json(200, self.session_state())
        elif name in EDITS:
            self.apply_edit(EDITS[name])
        else:
            self.send_json(404, {"error": f"Unknown action {name}"})

    def apply_edit(self, edit: Edit) -> None:
        """Run an edit on the current layout and commit it.

        A refused edit leaves the layout unchanged and sends the reason back.
        """

        length = int(self.headers.get("Content-Length", 0))
        params = json.loads(self.rfile.read(length) or b"{}")

        try:
            layout, result = edit(self.server.session.layout, params)
            self.server.session.commit(layout)
        except (ValueError, KeyError, TypeError) as error:
            self.send_json(400, {**self.session_state(), "error": str(error)})
            return

        self.send_json(200, {**self.session_state(), "result": result})

    def session_state(self) -> dict:
        """Return the current layout and whether undo and redo are possible."""

        session = self.server.session

        return {"layout": layout_to_dict(session.layout), "can_undo": session.can_undo, "can_redo": session.can_redo}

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
