"""A small local web server for the layout editor.

It serves the editor's web files and answers the editor's requests.
The browser sends one request per finished action, such as "add a wall from here to there".
The server applies it to the editor session and sends the whole new environment (and shown task) back,
with where every object ended up, since only Python knows the prefabs' shapes.
All geometry rules live in Python; the browser only draws and sends actions.
"""

import json
import mimetypes
from collections.abc import Callable
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from scene_toolkit.editor import object_edits, volume_edits
from scene_toolkit.editor.editor_session import ENVIRONMENT_LAYER, TASK_LAYER, EditorSession
from scene_toolkit.editor.object_edits import Stage
from scene_toolkit.editor.task_runner import TaskRunner
from scene_toolkit.layout.item_edits import add_opening, delete_item, move_opening, resize_opening
from scene_toolkit.layout.layout_file import Layout, layout_to_dict
from scene_toolkit.layout.property_edits import set_properties
from scene_toolkit.layout.wall_edits import add_wall, move_node, move_wall
from scene_toolkit.prefabs.prefab_info import PrefabCatalog
from scene_toolkit.task.task_edits import TASK_ITEM_IDS, move_task_item, rotate_task_item, set_task_properties
from scene_toolkit.task.task_file import Task, task_to_dict

# Each edit takes the stage (the environment with the shown task), the request's parameters,
# the prefab catalog and the active layer, and returns the new stage plus any extra result the editor needs.
# Edits only change the active layer: the environment's walls and furniture, or the shown task's objects.
Edit = Callable[[Stage, dict, PrefabCatalog, str], tuple[Stage, dict]]

# A change of one object: (stage, params, catalog) -> stage.
ObjectChange = Callable[[Stage, dict, PrefabCatalog], Stage]

LOCKED_ENVIRONMENT = "The environment is locked while editing a task; switch to the Environment layer"
LOCKED_TASK = "The task is locked while editing the environment; switch to the task's layer"


def layout_edit(change: Callable[[Layout, dict], Layout]) -> Edit:
    """Turn a change of the layout, like moving a wall, into an edit; it's refused in a task's layer."""

    def edit(stage: Stage, params: dict, catalog: PrefabCatalog, layer: str) -> tuple[Stage, dict]:
        check_layer(layer, ENVIRONMENT_LAYER)
        return replace(stage, layout=change(stage.layout, params)), {}

    return edit


def item_edit(
    change_layout: Callable[[Layout, dict], Layout] | None,
    change_object: ObjectChange,
    change_task: Callable[[Task, dict], Task],
    change_volume: ObjectChange | None = None,
) -> Edit:
    """Make an edit of one item by id, sent to the right place by what the id belongs to.

    The robot's start changes in the task, an object or a volume wherever it lives, and anything else
    in the layout. Without a layout change, ids of walls and such are refused as unknown objects.
    Items outside the active layer are refused.
    """

    def edit(stage: Stage, params: dict, catalog: PrefabCatalog, layer: str) -> tuple[Stage, dict]:
        item_id = params["id"]
        if item_id in TASK_ITEM_IDS:
            if stage.task is None:
                raise ValueError("Pick a task to edit the robot's start")
            check_layer(layer, TASK_LAYER)
            return replace(stage, task=change_task(stage.task, params)), {}

        volume_part = volume_edits.volume_part(stage, item_id)
        if volume_part and change_volume:
            check_layer(layer, TASK_LAYER if volume_part == object_edits.TASK_PART else ENVIRONMENT_LAYER)
            return change_volume(stage, params, catalog), {}

        part = object_edits.object_part(stage, item_id)
        if part or change_layout is None:
            check_layer(layer, TASK_LAYER if part == object_edits.TASK_PART else ENVIRONMENT_LAYER)
            return change_object(stage, params, catalog), {}

        check_layer(layer, ENVIRONMENT_LAYER)
        return replace(stage, layout=change_layout(stage.layout, params)), {}

    return edit


def check_layer(layer: str, needed: str) -> None:
    """Refuse an edit of a layer that isn't the active one."""

    if layer != needed:
        raise ValueError(LOCKED_ENVIRONMENT if needed == ENVIRONMENT_LAYER else LOCKED_TASK)


def edit_add_wall(stage: Stage, params: dict, catalog: PrefabCatalog, layer: str) -> tuple[Stage, dict]:
    """Add a wall; the end node is returned so the editor can keep drawing from it."""

    check_layer(layer, ENVIRONMENT_LAYER)
    layout, end_node = add_wall(stage.layout, tuple(params["start"]), tuple(params["end"]), params["snap_radius"])

    return replace(stage, layout=layout), {"end_node": end_node}


def active_part(layer: str) -> str:
    """Return the part new things go in for a layer: the layout's, or the task's."""

    return object_edits.TASK_PART if layer == TASK_LAYER else object_edits.LAYOUT_PART


def edit_add_object(stage: Stage, params: dict, catalog: PrefabCatalog, layer: str) -> tuple[Stage, dict]:
    """Put down a new object in the active layer; its id is returned so the editor can select it."""

    point = tuple(params["point"])
    stage, object_id = object_edits.add_object(
        stage, catalog, params["prefab"], point, params["snap_radius"], active_part(layer)
    )

    return stage, {"id": object_id}


def edit_add_volume(stage: Stage, params: dict, catalog: PrefabCatalog, layer: str) -> tuple[Stage, dict]:
    """Add a volume on the floor between two corners, in the active layer; its id is returned to select it."""

    corner, other = tuple(params["start"]), tuple(params["end"])
    stage, volume_id = volume_edits.add_volume(stage, catalog, corner, other, active_part(layer))

    return stage, {"id": volume_id}


def edit_fill_slot(stage: Stage, params: dict, catalog: PrefabCatalog, layer: str) -> tuple[Stage, dict]:
    """Add volumes that fill an object's slots, in the active layer; their ids are returned.

    The slot can be one name, or a list of names to fill several slots at once, like every shelf.
    """

    slots = params["slot"] if isinstance(params["slot"], list) else [params["slot"]]
    ids = []
    for slot in slots:
        stage, volume_id = volume_edits.fill_slot(stage, catalog, params["object"], slot, active_part(layer))
        ids.append(volume_id)

    return stage, {"ids": ids, "id": ids[0] if ids else None}


def edit_resize_volume(stage: Stage, params: dict, catalog: PrefabCatalog, layer: str) -> tuple[Stage, dict]:
    """Drag a corner of a volume in the active layer to a point."""

    part = volume_edits.volume_part(stage, params["id"])
    if part is None:
        raise ValueError(f"Unknown volume {params['id']}")
    check_layer(layer, TASK_LAYER if part == object_edits.TASK_PART else ENVIRONMENT_LAYER)
    stage = volume_edits.resize_volume(stage, catalog, params["id"], int(params["corner"]), tuple(params["point"]))

    return stage, {}


def edit_reseed(stage: Stage, params: dict, catalog: PrefabCatalog, layer: str) -> tuple[Stage, dict]:
    """Pick a new seed for the active layer's volumes."""

    return volume_edits.reseed(stage, active_part(layer)), {}


def refuse_deleting_task_item(task: Task, params: dict) -> Task:
    """Refuse deleting the robot's start: every task has one."""

    raise ValueError("The robot's start can't be deleted")


def refuse_anchoring_task_item(task: Task, params: dict) -> Task:
    """Refuse attaching the robot's start to anything: it always stands on the floor."""

    raise ValueError("The robot's start always stands on the floor")


EDITS: dict[str, Edit] = {
    "add_wall": edit_add_wall,
    "move_node": layout_edit(lambda layout, p: move_node(layout, p["node"], *p["point"], p["snap_radius"])),
    "move_wall": layout_edit(lambda layout, p: move_wall(layout, p["wall"], *p["delta"])),
    "add_opening": layout_edit(lambda layout, p: add_opening(layout, p["type"], *p["point"], p["snap_radius"])),
    "move_opening": layout_edit(lambda layout, p: move_opening(layout, p["id"], p["offset"])),
    "resize_opening": layout_edit(lambda layout, p: resize_opening(layout, p["id"], p["near"], p["far"])),
    "add_object": edit_add_object,
    "add_volume": edit_add_volume,
    "fill_slot": edit_fill_slot,
    "reseed": edit_reseed,
    "resize_volume": edit_resize_volume,
    "move_item": item_edit(
        None,
        lambda stage, p, catalog: object_edits.move_object(
            stage, catalog, p["id"], tuple(p["delta"]), p.get("snap_radius", 0.0)
        ),
        lambda task, p: move_task_item(task, p["id"], *p["delta"]),
        lambda stage, p, catalog: volume_edits.move_volume(stage, catalog, p["id"], tuple(p["delta"])),
    ),
    "rotate_item": item_edit(
        None,
        lambda stage, p, catalog: object_edits.rotate_object(stage, p["id"], p["rotation"]),
        lambda task, p: rotate_task_item(task, p["id"], p["rotation"]),
        lambda stage, p, catalog: volume_edits.rotate_volume(stage, p["id"], p["rotation"]),
    ),
    "set_properties": item_edit(
        lambda layout, p: set_properties(layout, p["id"], p["values"]),
        lambda stage, p, catalog: object_edits.set_object_properties(stage, catalog, p["id"], p["values"]),
        lambda task, p: set_task_properties(task, p["id"], p["values"]),
        lambda stage, p, catalog: volume_edits.set_volume_properties(stage, catalog, p["id"], p["values"]),
    ),
    "set_anchor": item_edit(
        None,
        lambda stage, p, catalog: object_edits.set_object_anchor(stage, catalog, p["id"], p["kind"]),
        refuse_anchoring_task_item,
        lambda stage, p, catalog: volume_edits.set_volume_anchor(stage, catalog, p["id"], p["kind"]),
    ),
    "delete": item_edit(
        lambda layout, p: delete_item(layout, p["id"]),
        lambda stage, p, catalog: object_edits.delete_object(stage, p["id"]),
        refuse_deleting_task_item,
        lambda stage, p, catalog: volume_edits.delete_volume(stage, p["id"]),
    ),
}


# Session actions work on the session itself: files, layers and tasks. (session, params) -> result for the editor.
SessionAction = Callable[[EditorSession, dict], dict]


def no_result(action: Callable[[EditorSession, dict], None]) -> SessionAction:
    """Turn a session action that returns nothing into one that returns an empty result."""

    def run(session: EditorSession, params: dict) -> dict:
        action(session, params)
        return {}

    return run


SESSION_ACTIONS: dict[str, SessionAction] = {
    "new_environment": no_result(lambda session, p: session.new_environment()),
    "open": no_result(lambda session, p: session.open_named(p["name"])),
    "save": lambda session, p: session.save(p.get("environment", False), p.get("tasks", []), p.get("confirmed", False)),
    "save_as": no_result(lambda session, p: session.save_as(p["name"])),
    "save_task_as": lambda session, p: session.save_task_as(p["name"], p["new_name"]),
    "rename": no_result(lambda session, p: session.rename(p["name"])),
    "show_task": no_result(lambda session, p: session.show_task(p["name"])),
    "set_layer": no_result(lambda session, p: session.set_layer(p["layer"])),
    "new_task": no_result(lambda session, p: session.new_task(p["name"])),
    "rename_task": no_result(lambda session, p: session.rename_task(p["name"], p["new_name"])),
    "delete_task": no_result(lambda session, p: session.delete_task(p["name"])),
}


class EditorServer(HTTPServer):
    """The HTTP server, holding what every request needs.

    With a task runner, the editor can run the shown task, like a simulation of it; without one it can't.
    """

    def __init__(
        self,
        port: int,
        session: EditorSession,
        catalog: PrefabCatalog,
        web_root: Path,
        studio_url: str,
        runner: TaskRunner | None = None,
    ) -> None:
        super().__init__(("localhost", port), EditorRequestHandler)
        self.session = session
        self.catalog = catalog
        self.web_root = web_root.resolve()
        self.studio_url = studio_url
        self.runner = runner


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
            self.send_json(200, {"environments": self.server.session.folders.environment_names()})
        elif self.path == "/api/run":
            self.send_json(200, self.run_state())
        else:
            self.send_web_file()

    def do_POST(self) -> None:
        """Apply undo, redo, a session action or an edit, and send back the new state."""

        name = self.path.removeprefix("/api/")
        session = self.server.session

        if name == "undo":
            session.undo()
            self.send_json(200, self.session_state())
        elif name == "redo":
            session.redo()
            self.send_json(200, self.session_state())
        elif name in SESSION_ACTIONS:
            self.apply_session_action(SESSION_ACTIONS[name])
        elif name == "run_task":
            self.apply_session_action(self.run_task)
        elif name == "stop_task":
            self.apply_session_action(self.stop_task)
        elif name in EDITS:
            self.apply_edit(EDITS[name])
        else:
            self.send_json(404, {"error": f"Unknown action {name}"})

    def read_params(self) -> dict:
        """Read the request's JSON parameters."""

        length = int(self.headers.get("Content-Length", 0))

        return json.loads(self.rfile.read(length) or b"{}")

    def apply_session_action(self, action: SessionAction) -> None:
        """Run a session action, like Save or New task; a refused one sends the reason back with the unchanged state."""

        try:
            result = action(self.server.session, self.read_params())
        except (ValueError, KeyError, TypeError, OSError) as error:
            self.send_json(400, {**self.session_state(), "error": str(error)})
            return

        self.send_json(200, {**self.session_state(), "result": result})

    def run_task(self, session: EditorSession, params: dict) -> dict:
        """Run the shown task as it is in the editor, saved or not, stopping any run that's going."""

        if self.server.runner is None:
            raise ValueError("This editor can't run tasks")
        if session.task is None:
            raise ValueError("Pick a task to run first")

        self.server.runner.run(session.layout, session.task, session.shown_task)
        return {}

    def stop_task(self, session: EditorSession, params: dict) -> dict:
        """Stop the run that's going, if any."""

        if self.server.runner:
            self.server.runner.stop()
        return {}

    def run_state(self) -> dict:
        """Tell whether tasks can be run, and how the latest run is doing."""

        runner = self.server.runner
        if runner is None:
            return {"available": False, "running": False, "failed": False, "message": ""}

        status = runner.status()
        return {"available": True, "running": status.running, "failed": status.failed, "message": status.message}

    def apply_edit(self, edit: Edit) -> None:
        """Run an edit on the stage of the active layer, keep every anchor valid, and commit it.

        A refused edit leaves everything unchanged and sends the reason back.
        """

        params = self.read_params()
        session = self.server.session
        before = session.document
        catalog = self.server.catalog

        try:
            stage, result = edit(object_edits.stage_of(before, session.shown_task), params, catalog, session.layer)
            after = object_edits.with_stage(before, session.shown_task, stage)
            kept = object_edits.keep_anchors(before, after, catalog)
            session.commit(volume_edits.keep_volume_anchors(before, kept, catalog))
        except (ValueError, KeyError, TypeError) as error:
            self.send_json(400, {**self.session_state(), "error": str(error)})
            return

        self.send_json(200, {**self.session_state(), "result": result})

    def session_state(self) -> dict:
        """Return the environment's layout, the shown task, where their objects stand, their volumes and what
        those spawned, the layers,
        the open environment, how the latest run of a task is doing, and whether undo and redo are possible.

        The task is None when no task is shown. The environment's name is None until it's saved.
        Broken tasks couldn't be read or don't fit the environment; they're listed with the reason.
        """

        session = self.server.session
        stage = object_edits.stage_of(session.document, session.shown_task)

        return {
            "layout": layout_to_dict(session.layout),
            "task": task_to_dict(session.task) if session.task else None,
            "objects": object_edits.describe_objects(stage, self.server.catalog),
            **volume_edits.describe_volumes(stage, self.server.catalog),
            "layers": {
                "active": session.layer,
                "task": session.shown_task,
                "tasks": list(session.document.tasks),
                "broken_tasks": session.broken_tasks,
            },
            "file": {
                "name": session.name,
                "unsaved": session.unsaved,
                "environment_unsaved": session.environment_unsaved,
                "unsaved_tasks": session.unsaved_tasks,
            },
            "run": self.run_state(),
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
