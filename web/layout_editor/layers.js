// The Layer button in the toolbar, and its menu of layers.
// An environment is edited in layers: the environment itself (walls, doors, windows, furniture)
// and, on top of it, a task (the robot's start and the task's objects). One task is shown at a time.
// Only the active layer can be edited; the other one is drawn, but locked (and faded when it's the task).
//
//   ✓ Task: test_task   ▸     clicking the row edits the task; ▸ opens the task menu
//     Environment             clicking the row edits the environment
//
// The task menu picks which task is shown, and makes, renames and deletes tasks.
// Those are edits, so undo takes them back. L switches between the two layers.

import { runAction, state } from "./editor_state.js";
import { addMenuEntry, addMenuHeading, askName, closePopup, openDropBox } from "./popups.js";

let afterChange = () => {};

// Connect the Layer button. onChange is called when the layer or the shown task changed.
export function connectLayers(onChange) {
  afterChange = onChange;
  document.getElementById("layers").addEventListener("click", (event) => {
    event.stopPropagation();
    showLayerMenu();
  });
}

// Show the active layer on the Layer button.
export function showLayers() {
  const layers = state.layers;
  const label = layers.active === "task" ? `Task ${layers.task}` : "Environment";
  document.getElementById("layers-label").textContent = `Layer: ${label}`;
}

// Switch to the other layer. With no task shown there's no task layer, so the menu opens to pick or make one.
export async function toggleLayer() {
  const layers = state.layers;
  if (layers.active === "task") {
    await useLayer("environment");
  } else if (layers.task) {
    await useLayer("task");
  } else {
    showLayerMenu(true);
  }
}

// Show the layer menu: the task layer on top of the environment layer, the active one checked.
// With taskMenuOpen, the task menu opens next to it right away.
function showLayerMenu(taskMenuOpen = false) {
  const layers = state.layers;
  const box = openDropBox(anchor(), "left", "menu layer-menu");

  // The task row: the layer's entry, the ▸ button, and the task menu that ▸ opens to the right.
  const taskRow = document.createElement("div");
  taskRow.className = "layer-row";
  box.appendChild(taskRow);

  const taskMenu = document.createElement("div");
  taskMenu.className = "menu task-menu";
  taskMenu.hidden = true;
  const toggleTaskMenu = () => {
    taskMenu.hidden = !taskMenu.hidden;
    if (!taskMenu.hidden && !taskMenu.childElementCount) {
      fillTaskMenu(taskMenu);
    }
  };

  // Without a task there's nothing to edit, so clicking the entry opens the task menu instead.
  const taskEntry = layerEntry(taskRow, `Task: ${layers.task ?? "none"}`, layers.active === "task", () =>
    layers.task ? useLayer("task") : toggleTaskMenu(),
  );
  taskEntry.title = layers.task ? "Edit the task's robot start and objects (L)" : "Pick a task to edit, or make one";

  const more = document.createElement("button");
  more.className = "more";
  more.textContent = "▸";
  more.title = "Pick, make, rename or delete tasks";
  more.addEventListener("click", toggleTaskMenu);
  taskRow.append(more, taskMenu);

  const environmentRow = document.createElement("div");
  environmentRow.className = "layer-row";
  box.appendChild(environmentRow);
  const environmentEntry = layerEntry(environmentRow, "Environment", layers.active === "environment", () =>
    useLayer("environment"),
  );
  environmentEntry.title = "Edit walls, doors, windows and furniture (L)";

  if (taskMenuOpen) {
    toggleTaskMenu();
  }
}

// Add a layer's entry to its row, checked when it's the active layer.
function layerEntry(row, label, checked, action) {
  const button = document.createElement("button");
  button.textContent = label;
  button.classList.toggle("checked", checked);
  button.addEventListener("click", action);
  row.appendChild(button);

  return button;
}

// Fill the task menu: the tasks to show, then making, renaming and deleting them.
// Picking a task shows it and edits it; picking No task edits the environment.
function fillTaskMenu(box) {
  const layers = state.layers;
  const pick = (name) => () => showTask(name);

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
  addMenuEntry(box, "New task…", () => askTaskName("new_task"));
  addMenuEntry(box, "Rename task…", () => askTaskName("rename_task"), { disabled: !layers.task });
  addMenuEntry(box, "Delete task…", deleteTask, { disabled: !layers.task });
}

// Close the menu and edit a layer.
async function useLayer(layer) {
  closePopup();
  if (state.layers.active !== layer) {
    await runAction("set_layer", { layer });
    afterChange();
  }
}

// Show a task and edit it; no task edits the environment.
async function showTask(name) {
  await runAction("show_task", { name });
  afterChange();
}

// Ask for the name of a new task, or a new name for the shown one.
function askTaskName(action) {
  const renaming = action === "rename_task";
  const current = state.layers.task;

  askName(anchor(), "left", {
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
async function deleteTask() {
  const name = state.layers.task;
  if (window.confirm(`Delete task ${name}? Its file is removed when you save.`)) {
    await runAction("delete_task", { name });
    afterChange();
  }
}

// The element the layer menu and the name boxes hang from.
function anchor() {
  return document.getElementById("layers-anchor");
}
