// The layout editor: modes, mouse and keyboard handling.
// The editor never changes the layout itself. It sends finished actions to the server
// and draws the layout the server sends back. During a drag it only draws a preview.
//
// Select mode: click an item to select it, drag a node or wall to move it, drag empty space to pan.
// Create modes (chosen from the Create menu):
//   Wall: click twice to draw a wall and keep clicking to draw connected walls, or drag for a single wall.
//         Esc or right-click ends the chain.
//   Window and Door: click on a wall to put one there.
// The select button, Esc or right-click (when no wall chain is active) goes back to select mode.
// In every mode: middle-drag or Space+drag pans, the mouse wheel zooms, Delete removes the selection.

import { fetchConfig, fetchState, sendAction } from "./api.js";
import { PlanView } from "./view.js";

const SNAP_PIXELS = 12; // How close the mouse must be to a node or wall to snap to it.
const DRAG_PIXELS = 4; // How far the mouse must move before a press counts as a drag.
const ZOOM_STEP = 1.1;
const DRAGGABLE_KINDS = ["node", "wall"];
const CREATE_LABELS = { wall: "Wall", window: "Window", door: "Door" };
const SHORTCUTS = { s: "select", w: "wall", n: "window", d: "door" };

const svg = document.getElementById("plan");
const createMenu = document.getElementById("create-menu");
const view = new PlanView(svg);

const state = {
  layout: null,
  canUndo: false,
  canRedo: false,
  mode: "select", // "select", or a create mode: "wall", "window" or "door".
  selection: null,
  chainStart: null, // World point where the next wall starts while drawing connected walls.
  cursor: null, // Mouse position in world meters.
  gesture: null, // What the mouse is doing right now: panning, dragging an item, or pressing in a create mode.
  preview: null, // A moved copy of the layout shown during a drag.
  spaceHeld: false,
};

// ---------- Server communication ----------

// Take over the layout and undo/redo state the server sent.
function applyState(serverState) {
  state.layout = serverState.layout;
  state.canUndo = serverState.can_undo;
  state.canRedo = serverState.can_redo;

  // Drop the selection when the selected item no longer exists.
  if (state.selection && !findItem(state.selection)) {
    state.selection = null;
  }
}

// Send an action to the server and show the result. Returns the action's result, or null when refused.
async function runAction(action, params = {}) {
  try {
    const response = await sendAction(action, params);
    applyState(response);
    showStatus("");

    return response.result ?? {};
  } catch (error) {
    if (error.state) {
      applyState(error.state);
    }
    showStatus(error.message, true);

    return null;
  } finally {
    state.preview = null;
    render();
  }
}

// ---------- Drawing ----------

// Redraw the top view and update the toolbar.
function render() {
  if (!state.layout) {
    return;
  }

  view.render(state.preview ?? state.layout, state.selection, previewLine());

  // The select button lights up in select mode; the Create button shows the active create mode.
  const creating = state.mode !== "select";
  document.getElementById("select").classList.toggle("active", !creating);
  const createButton = document.getElementById("create");
  createButton.classList.toggle("active", creating);
  createButton.textContent = creating ? `Create: ${CREATE_LABELS[state.mode]} ▾` : "Create ▾";

  document.getElementById("undo").disabled = !state.canUndo;
  document.getElementById("redo").disabled = !state.canRedo;
  svg.classList.toggle("create-mode", creating);
}

// Return the dashed line to show while drawing a wall, or null.
function previewLine() {
  if (state.mode !== "wall" || !state.cursor) {
    return null;
  }

  const gesture = state.gesture;
  if (gesture?.type === "create-press" && gesture.moved) {
    return [gesture.startWorld, state.cursor];
  }

  return state.chainStart ? [state.chainStart, state.cursor] : null;
}

// Show a message in the toolbar; errors are shown in red.
function showStatus(message, isError = false) {
  const status = document.getElementById("status");
  status.textContent = message;
  status.classList.toggle("error", isError);
}

// ---------- Modes and selection ----------

// Switch to select mode or one of the create modes.
function setMode(mode) {
  state.mode = mode;
  state.chainStart = null;
  state.selection = null;
  createMenu.hidden = true;
  render();
}

// Find any item in the layout by its id.
function findItem(id) {
  const { nodes, walls, openings, furniture } = state.layout;

  return [...nodes, ...walls, ...openings, ...furniture].find((item) => item.id === id);
}

// Return the kind and id of the item under the mouse, or null.
function itemUnderMouse(event) {
  const element = event.target.closest("[data-kind]");

  return element ? { kind: element.dataset.kind, id: element.dataset.id } : null;
}

// Return a copy of the layout with a node or wall shifted, used as the drag preview.
function movedLayout(item, deltaX, deltaY) {
  const layout = state.layout;
  const wall = layout.walls.find((candidate) => candidate.id === item.id);
  const moving = item.kind === "node" ? [item.id] : [wall.start, wall.end];

  const nodes = layout.nodes.map((node) =>
    moving.includes(node.id) ? { ...node, x: node.x + deltaX, y: node.y + deltaY } : node,
  );

  return { ...layout, nodes };
}

// The snap distance in meters, so snapping feels the same at every zoom level.
function snapRadius() {
  return SNAP_PIXELS / view.scale;
}

// ---------- Mouse ----------

// Start panning, dragging or creating, depending on the button, the mode and what's under the mouse.
function onPointerDown(event) {
  svg.setPointerCapture(event.pointerId);
  const screen = view.eventToScreen(event);
  const world = view.toWorld(...screen);

  // Middle button or Space+left button pans in every mode.
  if (event.button === 1 || (event.button === 0 && state.spaceHeld)) {
    state.gesture = { type: "pan", lastScreen: screen };
    return;
  }

  if (event.button === 2) {
    stepBack();
    return;
  }

  if (event.button !== 0) {
    return;
  }

  // Create modes: remember where the press started; the release decides what happens.
  if (state.mode !== "select") {
    state.gesture = { type: "create-press", startScreen: screen, startWorld: world, moved: false };
    return;
  }

  // Select mode: select what's under the mouse and get ready to drag it, or pan on empty space.
  const item = itemUnderMouse(event);
  state.selection = item?.id ?? null;
  if (item && DRAGGABLE_KINDS.includes(item.kind)) {
    state.gesture = { type: "drag", item, startScreen: screen, startWorld: world, moved: false };
  } else {
    state.gesture = { type: "pan", lastScreen: screen };
  }
  render();
}

// Update the pan, the drag preview or the wall preview as the mouse moves.
function onPointerMove(event) {
  const screen = view.eventToScreen(event);
  state.cursor = view.toWorld(...screen);
  const gesture = state.gesture;

  if (gesture?.type === "pan") {
    view.pan(screen[0] - gesture.lastScreen[0], screen[1] - gesture.lastScreen[1]);
    gesture.lastScreen = screen;
  } else if (gesture?.type === "drag" || gesture?.type === "create-press") {
    gesture.moved ||= distance(screen, gesture.startScreen) > DRAG_PIXELS;
  }

  if (gesture?.type === "drag" && gesture.moved) {
    const [deltaX, deltaY] = [state.cursor[0] - gesture.startWorld[0], state.cursor[1] - gesture.startWorld[1]];
    state.preview = movedLayout(gesture.item, deltaX, deltaY);
  }

  render();
}

// Finish the gesture: send a move, a wall, a window or a door to the server.
async function onPointerUp(event) {
  const gesture = state.gesture;
  state.gesture = null;
  const world = view.eventToWorld(event);

  if (gesture?.type === "drag" && gesture.moved) {
    await finishDrag(gesture, world);
  } else if (gesture?.type === "create-press" && state.mode === "wall") {
    await finishWallPress(gesture, world);
  } else if (gesture?.type === "create-press" && !gesture.moved) {
    await runAction("add_opening", { type: state.mode, point: world, snap_radius: snapRadius() });
  }
}

// Send a dragged node or wall to its new place.
async function finishDrag(gesture, world) {
  if (gesture.item.kind === "node") {
    await runAction("move_node", { node: gesture.item.id, point: world, snap_radius: snapRadius() });
  } else {
    const delta = [world[0] - gesture.startWorld[0], world[1] - gesture.startWorld[1]];
    await runAction("move_wall", { wall: gesture.item.id, delta });
  }
}

// In wall mode, a drag draws one wall and a click starts or continues a chain of walls.
async function finishWallPress(gesture, world) {
  if (gesture.moved && !state.chainStart) {
    await runAction("add_wall", { start: gesture.startWorld, end: world, snap_radius: snapRadius() });
    return;
  }

  if (!state.chainStart) {
    state.chainStart = world;
    render();
    return;
  }

  // Add the wall and continue the chain from the node where it ended.
  const result = await runAction("add_wall", { start: state.chainStart, end: world, snap_radius: snapRadius() });
  if (result) {
    const endNode = state.layout.nodes.find((node) => node.id === result.end_node);
    state.chainStart = [endNode.x, endNode.y];
    render();
  }
}

// Zoom around the mouse with the wheel.
function onWheel(event) {
  event.preventDefault();
  view.zoomAt(...view.eventToScreen(event), event.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP);
  render();
}

// Esc and right-click: end the wall chain first, then leave create mode, then clear the selection.
function stepBack() {
  if (state.chainStart) {
    state.chainStart = null;
    render();
  } else if (state.mode !== "select") {
    setMode("select");
  } else {
    state.selection = null;
    render();
  }
}

// ---------- Keyboard and toolbar ----------

// Handle keyboard shortcuts.
function onKeyDown(event) {
  const key = event.key.toLowerCase();
  const withControl = event.ctrlKey || event.metaKey;

  if (key === " ") {
    state.spaceHeld = true;
    event.preventDefault();
  } else if (key === "escape") {
    createMenu.hidden = true;
    stepBack();
  } else if (key === "delete" || key === "backspace") {
    deleteSelection();
  } else if (withControl && key === "z") {
    event.preventDefault();
    runAction(event.shiftKey ? "redo" : "undo");
  } else if (withControl && key === "y") {
    event.preventDefault();
    runAction("redo");
  } else if (!withControl && SHORTCUTS[key]) {
    setMode(SHORTCUTS[key]);
  }
}

// Remember when Space is released, so Space+drag stops panning.
function onKeyUp(event) {
  // Stop Space from also pressing the last clicked toolbar button.
  if (event.key === " ") {
    state.spaceHeld = false;
    event.preventDefault();
  }
}

// Delete the selected item.
function deleteSelection() {
  if (state.selection) {
    runAction("delete", { id: state.selection });
  }
}

// Open or close the Create menu. A click anywhere outside it closes it.
function toggleCreateMenu(event) {
  event.stopPropagation();
  createMenu.hidden = !createMenu.hidden;
}

// Return the distance between two screen points in pixels.
function distance([x1, y1], [x2, y2]) {
  return Math.hypot(x2 - x1, y2 - y1);
}

// ---------- Start ----------

// Load the layout, show Studio's 3D view and connect all controls.
async function start() {
  applyState(await fetchState());
  view.fit(state.layout);

  const config = await fetchConfig();
  document.getElementById("studio").src = config.studio_url;

  // Mouse and keyboard in the top view.
  svg.addEventListener("pointerdown", onPointerDown);
  svg.addEventListener("pointermove", onPointerMove);
  svg.addEventListener("pointerup", onPointerUp);
  svg.addEventListener("wheel", onWheel, { passive: false });
  svg.addEventListener("contextmenu", (event) => event.preventDefault());
  window.addEventListener("keydown", onKeyDown);
  window.addEventListener("keyup", onKeyUp);
  window.addEventListener("resize", render);

  // Toolbar and Create menu.
  document.getElementById("select").addEventListener("click", () => setMode("select"));
  document.getElementById("create").addEventListener("click", toggleCreateMenu);
  createMenu.querySelectorAll("[data-create]").forEach((option) => {
    option.addEventListener("click", () => setMode(option.dataset.create));
  });
  document.addEventListener("pointerdown", (event) => {
    if (!event.target.closest(".menu-anchor")) {
      createMenu.hidden = true;
    }
  });
  window.addEventListener("blur", () => (createMenu.hidden = true)); // Clicking into the 3D view.
  document.getElementById("undo").addEventListener("click", () => runAction("undo"));
  document.getElementById("redo").addEventListener("click", () => runAction("redo"));

  render();
}

start();
