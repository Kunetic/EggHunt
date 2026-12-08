// Holds the editor's state and keeps it in step with the server.
// The server owns the layout and task: every action sends a request and takes over what it gets back.
// Other modules register a listener to redraw after each action.

import { sendAction } from "./api.js";
import { kindOf } from "./properties.js";

export const state = {
  layout: null,
  canUndo: false,
  canRedo: false,
  mode: "select", // "select", or a create mode: "wall", "window", "door" or "object".
  file: null, // The open environment: its name (null until saved) and whether it has unsaved changes.
  layers: null, // The active layer ("environment" or "task"), the shown task, and the environment's tasks.
  run: null, // Whether tasks can be run here, and how the latest run is doing (see task_run.js).
  seeds: null, // The seeds the environment's and the task's volumes are filled from.
  prefabs: [], // The prefabs new objects can be made from.
  objectPrefab: null, // The prefab placed in object mode.
  selection: null,
  chainStart: null, // World point where the next wall starts while drawing connected walls.
  cursor: null, // Mouse position in world meters.
  gesture: null, // What the mouse is doing right now: panning, dragging an item, or pressing in a create mode.
  preview: null, // A changed copy of the layout shown during a drag.
  propertiesFor: null, // The item shown in the properties box.
  lastPress: { id: null, time: 0 }, // The last item pressed and when, for spotting double-clicks.
  lastError: "",
  spaceHeld: false,
};

const listeners = [];

// Call a function after every action, whether it succeeded or not.
export function onActionDone(listener) {
  listeners.push(listener);
}

// Take over the environment, the shown task, the layers and the undo/redo state the server sent.
// The robot's start spot lives in the task, but the top view treats it like any other item,
// so it's added to the layout here. Without a shown task there is no robot start to show.
// The layout's objects are swapped for the server's description of every shown object, environment and task alike,
// since only the server knows where each one ends up and how big it is. Volumes, of both layers, and the objects
// they spawned are added the same way.
export function applyState(serverState) {
  const objects = serverState.objects.map(placedObject);
  state.layout = {
    ...serverState.layout,
    robot_start: serverState.task?.robot_start ?? null,
    objects,
    volumes: serverState.volumes,
    spawned: serverState.spawned,
  };
  state.seeds = serverState.seeds;
  state.file = serverState.file;
  state.layers = serverState.layers;
  state.run = serverState.run;
  state.canUndo = serverState.can_undo;
  state.canRedo = serverState.can_redo;

  // Drop the selection when the selected item no longer exists.
  if (state.selection && !kindOf(state.layout, state.selection)) {
    state.selection = null;
  }
}

// Turn the server's description of an object into what the top view draws and drags:
// x, y and rotation (in degrees) are where it stands in the world.
// An object's rotation is kept relative to what it's anchored to; baseRotation is that thing's turn,
// so the editor can send a turn the way the server keeps it.
function placedObject(described) {
  const rotation = (described.pose.yaw * 180) / Math.PI;
  const baseRotation = rotation - (described.anchor.rotation ?? 0);

  return { ...described, x: described.pose.x, y: described.pose.y, rotation, baseRotation };
}

// Tell whether an item can be selected and edited in the active layer: the environment's walls, doors,
// windows and furniture in the environment layer; the task's objects and the robot's start in a task's layer.
export function isEditable(layout, id) {
  const editingTask = state.layers.active === "task";
  if (id === "robot") return editingTask;

  const item = layout.objects.find((candidate) => candidate.id === id);
  const inTask = item?.part === "task";

  return inTask === editingTask;
}

// Send an action to the server and show the result. Returns the action's result, or null when refused.
export async function runAction(action, params = {}) {
  try {
    const response = await sendAction(action, params);
    applyState(response);
    showStatus("");

    return response.result ?? {};
  } catch (error) {
    if (error.state) {
      applyState(error.state);
    }
    state.lastError = error.message;
    showStatus(error.message, true);

    return null;
  } finally {
    state.preview = null;
    listeners.forEach((listener) => listener());
  }
}

// Show a message in the toolbar; errors are shown in red.
export function showStatus(message, isError = false) {
  const status = document.getElementById("status");
  status.textContent = message;
  status.classList.toggle("error", isError);
}
