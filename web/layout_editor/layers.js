// The layer switcher in the toolbar: [ Environment | Task: name ▾ ].
// An environment is edited in layers: the environment itself (walls, doors, windows, furniture)
// and its tasks (the robot's start and the task's objects). One task is shown at a time.
// Clicking Environment edits the environment, with the shown task faded and locked on top.
// Picking a task from the menu shows it and edits it, with the environment locked underneath.
// The menu also makes, renames and deletes tasks; those are edits, so undo takes them back.

import { runAction, state } from "./editor_state.js";
import { addMenuEntry, addMenuHeading, askName, openDropBox } from "./popups.js";

// Connect the switcher's two buttons. afterChange is called when the layer or shown task changed.
export function connectLayers(afterChange) {
  document.getElementById("layer-environment").addEventListener("click", async () => {
    await runAction("set_layer", { layer: "environment" });
    afterChange();
  });

  document.getElementById("layer-task").addEventListener("click", (event) => {
    event.stopPropagation();
    showTaskMenu(afterChange);
  });
}

// Show which layer is active and which task is shown.
export function showLayers() {
  const layers = state.layers;
  const editingTask = layers.active === "task";

  document.getElementById("layer-environment").classList.toggle("active", !editingTask);
  document.getElementById("layer-task").classList.toggle("active", editingTask);
  document.getElementById("layer-task-label").textContent = `Task: ${layers.task ?? "none"}`;
}

// Show the task menu: the tasks to show, then making, renaming and deleting them.
function showTaskMenu(afterChange) {
  const layers = state.layers;
  const box = openDropBox(taskAnchor(), "left", "menu");
  const pick = (name) => async () => {
    await runAction("show_task", { name });
    afterChange();
  };

  addMenuEntry(box, "No task", pick(null), { checked: layers.task === null });
  if (layers.tasks.length || Object.keys(layers.broken_tasks).length) {
    addMenuHeading(box, "Tasks");
  }
  for (const name of layers.tasks) {
    addMenuEntry(box, name, pick(name), { checked: name === layers.task });
  }

  // Tasks whose files couldn't be read are listed, but can't be picked until the file is fixed.
  for (const [name, reason] of Object.entries(layers.broken_tasks)) {
    addMenuEntry(box, `${name} (broken)`, () => {}, { disabled: true, title: reason });
  }

  addMenuHeading(box);
  addMenuEntry(box, "New task…", () => askTaskName("new_task", afterChange));
  addMenuEntry(box, "Rename task…", () => askTaskName("rename_task", afterChange), { disabled: !layers.task });
  addMenuEntry(box, "Delete task…", () => deleteTask(afterChange), { disabled: !layers.task });
}

// Ask for the name of a new task, or a new name for the shown one.
function askTaskName(action, afterChange) {
  const renaming = action === "rename_task";
  const current = state.layers.task;

  askName(taskAnchor(), "left", {
    title: renaming ? `Rename task ${current}` : "New task",
    value: renaming ? current : "",
    placeholder: "task name",
    buttonLabel: renaming ? "Rename" : "Create",
    send: async (name) => {
      const params = renaming ? { name: current, new_name: name } : { name };
      if ((await runAction(action, params)) === null) {
        return state.lastError;
      }
      afterChange();
      return null;
    },
  });
}

// Delete the shown task after asking; its file goes on Save, and undo brings it back.
async function deleteTask(afterChange) {
  const name = state.layers.task;
  if (window.confirm(`Delete task ${name}? Its file is removed when you save.`)) {
    await runAction("delete_task", { name });
    afterChange();
  }
}

// The element the task menu's boxes hang from.
function taskAnchor() {
  return document.getElementById("task-anchor");
}
