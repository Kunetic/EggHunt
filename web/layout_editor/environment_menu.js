// The environment menu, opened with the ▸ next to the Environment layer in the layer menu (layers.js):
// the environments to open, New environment, Rename, Save environment and Save environment as.
// The editor works on a preview; the real files only change on Save, so the menu
// warns before New or opening another environment would throw away unsaved changes.
// Save environment saves only environment.json (saving.js); Save environment as copies the folder with its tasks.
// Ctrl+S and Ctrl+Shift+S save the active layer: the environment here, or the task (layers.js).
// The server does the work; this module only asks for names and shows the result.

import { fetchFiles } from "./api.js";
import { runAction, state } from "./editor_state.js";
import { addMenuEntry, addMenuHeading, askName, closePopup } from "./popups.js";
import { saveLayers, saveTaskAs } from "./saving.js";

const UNSAVED_WARNING = "There are unsaved changes. Throw them away?";

let afterSwitch = () => {};

// Connect Ctrl+S and Ctrl+Shift+S for the active layer, and the warning when leaving the page.
// onSwitch is called after a new environment was made or another one opened, so the editor can fit it into view.
export function connectEnvironmentMenu(onSwitch) {
  afterSwitch = onSwitch;

  window.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      const onTask = state.layers.active === "task";
      if (event.shiftKey) {
        onTask ? askTaskSaveName() : askForName("save_as");
      } else {
        onTask ? saveShownTask() : save();
      }
    }
  });

  // Browsers show their own question when a page with unsaved changes is closed.
  window.addEventListener("beforeunload", (event) => {
    if (state.file?.unsaved) {
      event.preventDefault();
    }
  });
}

// Show a dot in the toolbar when there are unsaved changes, and the environment's name in the page's title.
// The layer menu shows the name too.
export function showFileName() {
  const name = environmentName();
  const mark = document.getElementById("unsaved-mark");

  const layers = [
    ...(state.file.environment_unsaved ? ["the environment"] : []),
    ...state.file.unsaved_tasks.map((task) => `task ${task}`),
  ];
  mark.hidden = !state.file.unsaved;
  mark.title = `Unsaved changes in ${layers.join(", ") || name}`;
  document.title = `${state.file.unsaved ? "• " : ""}${name} - layout editor`;
}

// The open environment's name, for labels.
export function environmentName() {
  return state.file.name ?? "new environment";
}

// Fill the environment menu box: the environments to open, then making, renaming and saving.
export async function fillEnvironmentMenu(box) {
  const files = await fetchFiles();

  addMenuHeading(box, "Environments");
  for (const name of files.environments) {
    const open = () => name !== state.file.name && switchEnvironment(() => runAction("open", { name }));
    addMenuEntry(box, name, open, { checked: name === state.file.name });
  }

  addMenuHeading(box);
  addMenuEntry(box, "New environment…", () => askForName("new_environment"));
  addMenuEntry(box, "Rename environment…", () => askForName("rename"), { disabled: !state.file.name });

  addMenuHeading(box);
  const onEnvironment = state.layers.active === "environment";
  addMenuEntry(box, "Save environment", save, { shortcut: onEnvironment ? "Ctrl+S" : undefined });
  addMenuEntry(box, "Save environment as…", () => askForName("save_as"), {
    shortcut: onEnvironment ? "Ctrl+Shift+S" : undefined,
    title: "Copy the environment, with all its tasks, to a new folder",
  });
}

// Ask for a name for a new environment, Save as or Rename, then send it.
function askForName(action) {
  if (action === "rename" && !state.file.name) {
    return;
  }
  if (action === "new_environment" && state.file.unsaved && !window.confirm(UNSAVED_WARNING)) {
    return;
  }

  const labels = {
    new_environment: ["New environment", "Create", ""],
    save_as: ["Save environment as", "Save", state.file.name ?? ""],
    rename: ["Rename environment", "Rename", state.file.name],
  };
  const [title, buttonLabel, value] = labels[action];

  askName(document.getElementById("layers-anchor"), "left", {
    title,
    value,
    placeholder: "environment name",
    buttonLabel,
    send: (name) => (action === "new_environment" ? newEnvironment(name) : sendName(action, name)),
  });
}

// Send Save as or Rename; returns null when it worked, or the reason it was refused.
async function sendName(action, name) {
  return (await runAction(action, { name })) === null ? state.lastError : null;
}

// Start a new environment and save it right away under its name, so it always has one.
// A name that's taken is refused before the open environment is left.
async function newEnvironment(name) {
  const files = await fetchFiles();
  if (files.environments.includes(name)) {
    return `An environment named ${name} already exists`;
  }
  if ((await runAction("new_environment")) === null) {
    return state.lastError;
  }
  afterSwitch();

  return sendName("save_as", name);
}

// Save the environment; one that was never saved asks for a name first.
async function save() {
  if (!state.file.name) {
    askForName("save_as");
    return;
  }

  closePopup();
  await saveLayers(true, []);
}

// Save the shown task.
export async function saveShownTask() {
  closePopup();
  await saveLayers(false, [state.layers.task]);
}

// Ask for a new name for the shown task, then save it under that name and edit that one.
export function askTaskSaveName() {
  const current = state.layers.task;
  askName(document.getElementById("layers-anchor"), "left", {
    title: `Save task ${current} as`,
    value: current,
    placeholder: "task name",
    buttonLabel: "Save",
    send: (name) => saveTaskAs(current, name),
  });
}

// Open another environment, after asking when there are unsaved changes.
async function switchEnvironment(open) {
  if (state.file.unsaved && !window.confirm(UNSAVED_WARNING)) {
    return;
  }

  if ((await open()) !== null) {
    afterSwitch();
  }
}
