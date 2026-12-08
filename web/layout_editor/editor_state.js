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
  file: null, // The open file: its kind ("layout" or "task"), name (null until saved) and whether it's unsaved.
  hasTask: false, // Whether a task file is open, so task objects and the robot's start can be edited.
  prefabs: [], // The prefabs new objects can be made from.
  objectPrefab: null, // The prefab placed in object mode.
  objectPart: "layout", // Whether new objects go in the layout or the task.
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

// Take over the layout, task and undo/redo state the server sent.
// The robot's start spot lives in the task file, but the top view treats it like any other item,
// so it's added to the layout here. Without a task file there is no robot start to show.
// The layout's objects are swapped for the server's description of every object, layout and task alike,
// since only the server knows where each one ends up and how big it is.
export function applyState(serverState) {
  const objects = serverState.objects.map(placedObject);
  state.layout = { ...serverState.layout, robot_start: serverState.task?.robot_start ?? null, objects };
  state.hasTask = Boolean(serverState.task);
  state.file = serverState.file;
  if (!state.hasTask) {
    state.objectPart = "layout";
  }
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
