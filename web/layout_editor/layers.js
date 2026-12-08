// The Layer button in the toolbar, and its menu of layers.
// An environment is edited in layers: the environment itself (walls, doors, windows, furniture)
// and, on top of it, a task (the robot's start and the task's objects). One task is shown at a time.
// Only the active layer can be edited; the other one is drawn faded, and locked.
//
//   ✓ Task: test_task ●      [💾] ▸     clicking the row edits the task; ▸ opens the task menu
//     Environment: test_room ● [💾] ▸   clicking the row edits the environment; ▸ opens the environment menu
//
// A blue dot marks a layer with unsaved changes, and a save button (a disk) saves just that layer; each layer is saved on its own (saving.js).
// While any layer has unsaved changes, the Layer button itself carries a save-all button (two disks), left of its ▾.
// The task menu picks which task is shown, makes, renames, deletes and saves tasks, and runs the shown one
// (task_run.js). Making, renaming and deleting change the task files at once, so undo doesn't take them back.
// The environment menu opens, makes, renames and saves environments (environment_menu.js).
// L switches between the two layers.

import { runAction, state } from "./editor_state.js";
import {
  askTaskSaveName,
  environmentName,
  fillEnvironmentMenu,
  saveEnvironment,
  saveShownTask,
} from "./environment_menu.js";
import { isUnsaved, saveLayers, unsavedDot } from "./saving.js";
import { runTask, stopRun } from "./task_run.js";
import { addMenuEntry, addMenuHeading, askName, closePopup, openDropBox } from "./popups.js";

let afterChange = () => {};

// Connect the Layer button. onChange is called when the layer or the shown task changed.
export function connectLayers(onChange) {
  afterChange = onChange;
  document.getElementById("layers").addEventListener("click", (event) => {
    event.stopPropagation();
    showLayerMenu();
  });

  const saveAll = document.getElementById("save-all");
  saveAll.innerHTML = SAVE_ALL_ICON;
  saveAll.addEventListener("click", (event) => {
    event.stopPropagation();
    saveAllLayers();
  });
}

// Show the active layer on the Layer button, with a dot when it has unsaved changes.
export function showLayers() {
  const layers = state.layers;
  const onTask = layers.active === "task";
  const label = onTask ? `Task ${layers.task}` : "Environment";
  const unsaved = onTask ? isUnsaved(layers.task) : isUnsaved();
  document.getElementById("layers-label").innerHTML = `Layer: ${label}${unsavedDot(unsaved)}`;

  const anyUnsaved = isUnsaved() || Boolean(layers.task && isUnsaved(layers.task));
  document.getElementById("save-all").hidden = !anyUnsaved;
  document.getElementById("layers-anchor").classList.toggle("can-save-all", anyUnsaved);
}

// Save the environment and the shown task, those of them with unsaved changes.
// An environment that was never saved needs a name first, so then only that is asked for.
async function saveAllLayers() {
  const task = state.layers.task;
  const tasks = task && isUnsaved(task) ? [task] : [];
  if (isUnsaved() && !state.file.name) {
    await saveEnvironment();
    return;
  }

  closePopup();
  await saveLayers(isUnsaved(), tasks);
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
// Each row's ▸ opens a menu to its right: the task menu, or the environment menu (environment_menu.js).
// With taskMenuOpen, the task menu opens right away.
function showLayerMenu(taskMenuOpen = false) {
  const layers = state.layers;
  const box = openDropBox(anchor(), "left", "menu layer-menu");

  // Without a task there's nothing to edit, so clicking the task layer opens the task menu instead.
  const taskUnsaved = Boolean(layers.task && isUnsaved(layers.task));
  const taskRow = layerRow(box, {
    label: `Task: ${layers.task ?? "none"}${unsavedDot(taskUnsaved)}`,
    checked: layers.active === "task",
    title: layers.task ? "Edit the task's robot start and objects (L)" : "Pick a task to edit, or make one",
    action: (toggleMenu) => (layers.task ? useLayer("task") : toggleMenu()),
    menuTitle: "Pick, make, rename, delete, save or run tasks",
    fillMenu: fillTaskMenu,
    save: taskUnsaved ? { action: saveShownTask, title: `Save task ${layers.task}` } : null,
  });

  layerRow(box, {
    label: `Environment: ${environmentName()}${unsavedDot(isUnsaved())}`,
    checked: layers.active === "environment",
    title: "Edit walls, doors, windows and furniture (L)",
    action: () => useLayer("environment"),
    menuTitle: "Open, make, rename or save environments",
    fillMenu: fillEnvironmentMenu,
    save: isUnsaved() ? { action: saveEnvironment, title: "Save the environment" } : null,
  });

  if (taskMenuOpen) {
    taskRow.toggleMenu();
  }
}

// Add a layer's row to the menu: its entry, checked when it's the active layer, and a ▸ button that
// opens the layer's own menu to the right, filled by fillMenu the first time. Only one of those is open at a time.
// Clicking the entry runs action, which gets the function that opens or closes the layer's menu.
// With save ({action, title}), a save button sits just left of the ▸, for a layer with unsaved changes.
function layerRow(box, { label, checked, title, action, menuTitle, fillMenu, save = null }) {
  const row = document.createElement("div");
  row.className = "layer-row";

  const menu = document.createElement("div");
  menu.className = "menu side-menu";
  menu.hidden = true;
  const toggleMenu = () => {
    const opening = menu.hidden;
    box.querySelectorAll(".side-menu").forEach((other) => (other.hidden = true));
    menu.hidden = !opening;
    if (opening && !menu.childElementCount) {
      fillMenu(menu);
    }
  };

  const entry = document.createElement("button");
  entry.innerHTML = label; // Names are plain letters, digits, - and _; the label may end in an unsaved dot.
  entry.title = title;
  entry.classList.toggle("checked", checked);
  entry.addEventListener("click", () => action(toggleMenu));

  const more = document.createElement("button");
  more.className = "more";
  more.textContent = "▸";
  more.title = menuTitle;
  more.addEventListener("click", toggleMenu);

  row.append(entry);
  if (save) {
    row.append(saveButton(save));
  }
  row.append(more, menu);
  box.appendChild(row);

  return { toggleMenu };
}

// A square button with a floppy-disk icon that saves one layer.
function saveButton({ action, title }) {
  const button = document.createElement("button");
  button.className = "save-layer";
  button.title = title;
  button.innerHTML = SAVE_ICON;
  button.addEventListener("click", action);

  return button;
}

const SAVE_ICON = `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
  <path d="M2 1.5h9.5l3 3v10H2z" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/>
  <rect x="4.5" y="1.5" width="6" height="4" fill="none" stroke="currentColor" stroke-width="1.3"/>
  <rect x="4" y="9" width="8" height="5.5" fill="none" stroke="currentColor" stroke-width="1.3"/>
</svg>`;

// Two disks, one behind the other: save everything.
const SAVE_ALL_ICON = `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
  <path d="M4.5 4.5V1h8l3 3v8h-3.5" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/>
  <path d="M1 4.5h8l3 3v8H1z" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/>
  <rect x="3" y="4.5" width="5" height="3" fill="none" stroke="currentColor" stroke-width="1.2"/>
  <rect x="2.8" y="11" width="7.4" height="4.5" fill="none" stroke="currentColor" stroke-width="1.2"/>
</svg>`;

// Fill the task menu: the tasks to show (• for unsaved ones), then making, renaming, deleting, saving and running.
// Picking a task shows it and edits it; picking No task edits the environment.
function fillTaskMenu(box) {
  const layers = state.layers;
  const pick = (name) => () => showTask(name);

  addMenuEntry(box, "No task", pick(null), { checked: layers.task === null });
  if (layers.tasks.length || Object.keys(layers.broken_tasks).length) {
    addMenuHeading(box, "Tasks");
  }
  for (const name of layers.tasks) {
    addMenuEntry(box, `${name}${unsavedDot(isUnsaved(name))}`, pick(name), { checked: name === layers.task });
  }

  // Tasks whose files couldn't be read are listed, but can't be picked until the file is fixed.
  for (const [name, reason] of Object.entries(layers.broken_tasks)) {
    addMenuEntry(box, `${name} (broken)`, () => {}, { disabled: true, title: reason });
  }

  addMenuHeading(box);
  addMenuEntry(box, "New task…", () => askTaskName("new_task"));
  addMenuEntry(box, "Rename task…", () => askTaskName("rename_task"), { disabled: !layers.task });
  addMenuEntry(box, "Delete task…", deleteTask, { disabled: !layers.task });

  const onTask = layers.active === "task";
  addMenuHeading(box);
  addMenuEntry(box, "Save task", saveShownTask, { disabled: !layers.task, shortcut: onTask ? "Ctrl+S" : undefined });
  addMenuEntry(box, "Save task as…", askTaskSaveName, {
    disabled: !layers.task,
    shortcut: onTask ? "Ctrl+Shift+S" : undefined,
  });

  // Running the shown task, as it is in the editor; only when the project can run tasks.
  if (state.run.available) {
    addMenuHeading(box);
    addMenuEntry(box, state.run.running ? "Run task again" : "Run task", runTask, { disabled: !layers.task });
    if (state.run.running) {
      addMenuEntry(box, "Stop run", stopRun);
    }
  }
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

// Delete the shown task and its file, after asking; undo doesn't bring it back.
async function deleteTask() {
  const name = state.layers.task;
  if (window.confirm(`Delete task ${name}? Its file is removed, and this can't be undone.`)) {
    await runAction("delete_task", { name });
    afterChange();
  }
}

// The element the layer menu and the name boxes hang from.
function anchor() {
  return document.getElementById("layers-anchor");
}
