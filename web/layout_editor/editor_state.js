// Holds the editor's state and keeps it in step with the server.
// The server owns the layout and task: every action sends a request and takes over what it gets back.
// Other modules register a listener to redraw after each action.

import { sendAction } from "./api.js";
import { kindOf } from "./properties.js";

export const state = {
  layout: null,
  canUndo: false,
  canRedo: false,
  mode: "select", // "select", or a create mode: "wall", "window" or "door".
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
export function applyState(serverState) {
  state.layout = { ...serverState.layout, robot_start: serverState.task?.robot_start ?? null };
  state.canUndo = serverState.can_undo;
  state.canRedo = serverState.can_redo;

  // Drop the selection when the selected item no longer exists.
  if (state.selection && !kindOf(state.layout, state.selection)) {
    state.selection = null;
  }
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
