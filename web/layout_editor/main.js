// The layout editor: modes, mouse and keyboard handling.
// The editor never changes the layout itself. It sends finished actions to the server
// and draws the layout the server sends back. During a drag it only draws a preview.
//
// Select mode: click an item to select it. Drag nodes, walls, doors and windows to move them;
// drag the end handles of a selected door or window to change its width. Drag empty space to pan.
// Double-click an item to open its properties. The right-click menu is handled in item_menus.js.
// Create modes (from the Create menu):
//   Wall: click twice to draw a wall and keep clicking to draw connected walls, or drag for a single wall.
//         Esc or right-click ends the chain.
//   Window and Door: click on a wall to put one there.
//   Object: click to put down an object of the chosen prefab, in the active layer.
//           Like a dragged object, it lands on what it's put on: a table's top, against a wall, or the floor.
//   Volume: drag out a box on the floor to make a volume in the active layer, then fill in its rules
//           in its properties. A volume is moved by dragging its edge or its name, and resized by dragging
//           any of the four corner handles of a selected volume.
// The select button, Esc or right-click (when no wall chain is active) goes back to select mode.
// In every mode: middle-drag or Space+drag pans, the mouse wheel zooms, Delete removes the selection.
// The Layer button (layers.js) picks what's edited: the environment, or one of its tasks.
// Its menu also opens, makes and saves environments (environment_menu.js); Ctrl+S saves.
// Only the active layer can be selected and changed; walls, doors and windows only in the environment layer.

import { fetchConfig, fetchPrefabs, fetchState } from "./api.js";
import { previewLayout } from "./drag_preview.js";
import { applyState, onActionDone, runAction, showStatus, state } from "./editor_state.js";
import { connectEnvironmentMenu, showFileName } from "./environment_menu.js";
import { connectLayers, showLayers, toggleLayer } from "./layers.js";
import { connectItemMenus, openProperties, refreshProperties } from "./item_menus.js";
import { closePopup, isPopupOpen } from "./popups.js";
import { PlanView } from "./view.js";

const SNAP_PIXELS = 12; // How close the mouse must be to a node or wall to snap to it.
const DRAG_PIXELS = 4; // How far the mouse must move before a press counts as a drag.
const DOUBLE_CLICK_MS = 400; // Two presses on the same item within this time open its properties.
const ZOOM_STEP = 1.1;
const DRAGGABLE_KINDS = ["node", "wall", "opening", "opening-end", "object", "robot", "rotate", "volume", "volume-corner"];
const CREATE_LABELS = { wall: "Wall", window: "Window", door: "Door", volume: "Volume" };
const SHORTCUTS = { s: "select", w: "wall", n: "window", d: "door", v: "volume" };
const STRUCTURE_MODES = ["wall", "window", "door"]; // Create modes for the environment layer only.

const svg = document.getElementById("plan");
const createMenu = document.getElementById("create-menu");
const view = new PlanView(svg);

// ---------- Drawing ----------

// Redraw the top view and update the toolbar.
function render() {
  if (!state.layout) {
    return;
  }

  const editingTask = state.layers.active === "task";
  view.render(state.preview ?? state.layout, state.selection, previewLine(), editingTask, previewBox());

  // The select button lights up in select mode; the Create button shows the active create mode.
  const creating = state.mode !== "select";
  document.getElementById("select").classList.toggle("active", !creating);
  document.getElementById("create").classList.toggle("active", creating);
  document.getElementById("create-label").textContent = creating ? `Create: ${createLabel()}` : "Create";
  document.getElementById("structure-entries").hidden = editingTask;

  showFileName();
  showLayers();
  document.getElementById("undo").disabled = !state.canUndo;
  document.getElementById("redo").disabled = !state.canRedo;
  svg.classList.toggle("create-mode", creating);
}

// Return the name of the create mode, like "Wall" or "Cabinet".
function createLabel() {
  return state.mode === "object" ? capitalize(state.objectPrefab) : CREATE_LABELS[state.mode];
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

// Return the two corners of the volume being dragged out, or null.
function previewBox() {
  const gesture = state.gesture;
  if (state.mode !== "volume" || gesture?.type !== "create-press" || !gesture.moved || !state.cursor) {
    return null;
  }

  return [gesture.startWorld, state.cursor];
}

// ---------- Modes and selection ----------

// Switch to select mode or one of the create modes; object mode also needs the prefab to place.
// Walls, doors and windows belong to the environment, so their modes do nothing while editing a task.
function setMode(mode, prefab = null) {
  if (STRUCTURE_MODES.includes(mode) && state.layers.active === "task") {
    return;
  }

  state.mode = mode;
  state.objectPrefab = prefab;
  state.chainStart = null;
  state.selection = null;
  createMenu.hidden = true;
  closePopup();
  render();
}

// Return the kind, id and (for door and window handles) end of the item under a screen point, or null.
function itemAt(clientX, clientY) {
  const element = document.elementFromPoint(clientX, clientY)?.closest("[data-kind]");

  return element ? { kind: element.dataset.kind, id: element.dataset.id, end: element.dataset.end } : null;
}

// Tell whether this press on an item comes quickly after a press on the same item.
// The editor detects double-clicks itself, because redrawing on the first press
// stops some browsers from sending their own double-click event.
function isDoubleClick(item) {
  const now = performance.now();
  const last = state.lastPress;
  const isDouble = Boolean(item) && item.id === last.id && now - last.time < DOUBLE_CLICK_MS;
  state.lastPress = isDouble ? { id: null, time: 0 } : { id: item?.id ?? null, time: now };

  return isDouble;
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

  // Right button: in create modes it steps back; in select mode the right-click menu opens instead.
  if (event.button === 2 && state.mode !== "select") {
    stepBack();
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
  const item = itemAt(event.clientX, event.clientY);
  if (isDoubleClick(item)) {
    openProperties(item.id, event.clientX, event.clientY);
    return;
  }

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
    state.preview = previewLayout(state.layout, gesture.item, gesture.startWorld, state.cursor);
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
  } else if (gesture?.type === "create-press" && state.mode === "volume") {
    await finishVolumePress(gesture, world);
  } else if (gesture?.type === "create-press" && !gesture.moved && state.mode === "object") {
    const params = { prefab: state.objectPrefab, point: world, snap_radius: snapRadius() };
    await runAction("add_object", params);
  } else if (gesture?.type === "create-press" && !gesture.moved) {
    await runAction("add_opening", { type: state.mode, point: world, snap_radius: snapRadius() });
  }
}

// Send a dragged item to its new place.
async function finishDrag(gesture, world) {
  const { kind, id } = gesture.item;

  if (kind === "node") {
    await runAction("move_node", { node: id, point: world, snap_radius: snapRadius() });
  } else if (kind === "wall") {
    await runAction("move_wall", { wall: id, delta: dragDistance(gesture, world) });
  } else if (kind === "volume-corner") {
    await runAction("resize_volume", { id, corner: Number(gesture.item.end), point: world });
  } else if (kind === "object" || kind === "robot" || kind === "volume") {
    await runAction("move_item", { id, delta: dragDistance(gesture, world), snap_radius: snapRadius() });
  } else if (kind === "rotate" && id === "robot") {
    // Send the angle the preview shows; the server snaps and rounds it.
    await runAction("rotate_item", { id, rotation: state.preview.robot_start.rotation });
  } else if (kind === "rotate") {
    // An object keeps its turn relative to what it's anchored to, so send it that way.
    const turned = state.preview.objects.find((item) => item.id === id);
    await runAction("rotate_item", { id, rotation: turned.rotation - turned.baseRotation });
  } else {
    // Doors and windows: send where the preview put them; the server rounds to the grid.
    const moved = state.preview.openings.find((opening) => opening.id === id);
    if (kind === "opening") {
      await runAction("move_opening", { id, offset: moved.offset });
    } else {
      await runAction("resize_opening", { id, near: moved.offset, far: moved.offset + moved.width });
    }
  }
}

// Return how far the mouse moved during a drag, in world meters.
function dragDistance(gesture, world) {
  return [world[0] - gesture.startWorld[0], world[1] - gesture.startWorld[1]];
}

// In volume mode, a drag draws a volume on the floor between its two corners, then selects it.
async function finishVolumePress(gesture, world) {
  if (!gesture.moved) {
    showStatus("Drag out a box to make a volume");
    return;
  }

  const result = await runAction("add_volume", { start: gesture.startWorld, end: world });
  if (result) {
    setMode("select");
    state.selection = result.id;
    render();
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

// Handle keyboard shortcuts. While typing in the properties box, only Esc is handled here.
function onKeyDown(event) {
  const key = event.key.toLowerCase();
  const withControl = event.ctrlKey || event.metaKey;
  const typing = event.target.tagName === "INPUT";

  if (key === "escape") {
    escape();
  } else if (typing) {
    return;
  } else if (key === " ") {
    state.spaceHeld = true;
    event.preventDefault();
  } else if (key === "delete" || key === "backspace") {
    deleteSelection();
  } else if (withControl && key === "z") {
    event.preventDefault();
    runAction(event.shiftKey ? "redo" : "undo");
  } else if (withControl && key === "y") {
    event.preventDefault();
    runAction("redo");
  } else if (!withControl && key === "l") {
    toggleLayer();
  } else if (!withControl && SHORTCUTS[key]) {
    setMode(SHORTCUTS[key]);
  }
}

// Esc closes an open menu or box first; otherwise it steps back.
function escape() {
  if (isPopupOpen() || !createMenu.hidden) {
    closePopup();
    createMenu.hidden = true;
  } else {
    stepBack();
  }
}

// Remember when Space is released, so Space+drag stops panning.
function onKeyUp(event) {
  // Stop Space from also pressing the last clicked toolbar button.
  if (event.key === " " && event.target.tagName !== "INPUT") {
    state.spaceHeld = false;
    event.preventDefault();
  }
}

// Delete the selected item. The robot's start spot can't be deleted.
function deleteSelection() {
  if (state.selection && state.selection !== "robot") {
    runAction("delete", { id: state.selection });
  }
}

// Open or close the Create menu. A click anywhere outside it closes it.
function toggleCreateMenu(event) {
  event.stopPropagation();
  createMenu.hidden = !createMenu.hidden;
}

// Fill the Create menu's Objects section with one entry per prefab.
function fillObjectEntries() {
  const entries = document.getElementById("object-entries");
  for (const prefab of state.prefabs) {
    const button = document.createElement("button");
    button.textContent = capitalize(prefab);
    button.addEventListener("click", () => setMode("object", prefab));
    entries.appendChild(button);
  }
}

// Make the first letter a capital.
function capitalize(text) {
  return text.charAt(0).toUpperCase() + text.slice(1);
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
  state.prefabs = await fetchPrefabs();
  fillObjectEntries();

  // Redraw after every action, and keep an open properties box up to date.
  onActionDone(() => {
    render();
    refreshProperties();
  });

  // Mouse and keyboard in the top view.
  svg.addEventListener("pointerdown", onPointerDown);
  svg.addEventListener("pointermove", onPointerMove);
  svg.addEventListener("pointerup", onPointerUp);
  svg.addEventListener("wheel", onWheel, { passive: false });
  connectItemMenus(svg, { itemAt, worldAt: (event) => view.eventToWorld(event), setMode, deleteSelection, render });
  connectEnvironmentMenu(() => {
    setMode("select");
    view.fit(state.layout);
    render();
  });
  connectLayers(() => setMode("select")); // A new layer starts in select mode, with nothing selected.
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
