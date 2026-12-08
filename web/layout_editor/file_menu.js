// The file menu, opened with the ☰ button at the right end of the toolbar above the top view:
// New environment, Open, Save, Save as and Rename. An environment is saved with all its tasks.
// The editor works on a preview; the real files only change on Save, so the menu
// warns before New or Open would throw away unsaved changes. The server does the work;
// this module only asks for names and shows the result.

import { fetchFiles } from "./api.js";
import { runAction, state } from "./editor_state.js";
import { addMenuEntry, addMenuHeading, askName, closePopup, openDropBox } from "./popups.js";

const UNSAVED_WARNING = "There are unsaved changes. Throw them away?";

// Connect the ☰ button, Ctrl+S and Ctrl+Shift+S, and the warning when leaving the page.
// afterSwitch is called after New or Open, so the editor can fit the new environment into view.
export function connectFileMenu(afterSwitch) {
  document.getElementById("file-menu").addEventListener("click", (event) => {
    event.stopPropagation();
    showFileMenu(afterSwitch);
  });

  window.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      event.shiftKey ? askForName("save_as") : save();
    }
  });

  // Browsers show their own question when a page with unsaved changes is closed.
  window.addEventListener("beforeunload", (event) => {
    if (state.file?.unsaved) {
      event.preventDefault();
    }
  });
}

// Show the environment's name in the toolbar, with a dot when there are unsaved changes.
export function showFileName() {
  const label = document.getElementById("file-name");
  const file = state.file;
  const name = file.name ?? "new environment";

  label.textContent = name;
  label.title = name;
  document.getElementById("unsaved-mark").hidden = !file.unsaved;
  document.title = `${file.unsaved ? "• " : ""}${name} - layout editor`;
}

// Show the file menu below the ☰ button.
function showFileMenu(afterSwitch) {
  const box = openDropBox(fileAnchor(), "right", "menu");

  addMenuEntry(box, "New environment", () => switchEnvironment("new_environment", {}, afterSwitch));
  addMenuEntry(box, "Open…", () => showEnvironmentList(afterSwitch));
  addMenuEntry(box, "Save", save, { shortcut: "Ctrl+S" });
  addMenuEntry(box, "Save as…", () => askForName("save_as"), { shortcut: "Ctrl+Shift+S" });
  addMenuEntry(box, "Rename…", () => askForName("rename"), { disabled: !state.file.name });
}

// Show the environments there are, to pick one to open.
async function showEnvironmentList(afterSwitch) {
  const files = await fetchFiles();
  const box = openDropBox(fileAnchor(), "right", "menu");

  addMenuHeading(box, "Environments");
  for (const name of files.environments) {
    addMenuEntry(box, name, () => switchEnvironment("open", { name }, afterSwitch), { checked: name === state.file.name });
  }
}

// Ask for a name for Save as or Rename, then send it.
function askForName(action) {
  if (action === "rename" && !state.file.name) {
    return;
  }

  askName(fileAnchor(), "right", {
    title: action === "rename" ? "Rename environment" : "Save environment as",
    value: state.file.name ?? "",
    placeholder: "environment name",
    buttonLabel: action === "rename" ? "Rename" : "Save",
    send: async (name) => ((await runAction(action, { name })) === null ? state.lastError : null),
  });
}

// Save the environment and its tasks; one that was never saved asks for a name first.
async function save() {
  if (!state.file.name) {
    askForName("save_as");
    return;
  }

  closePopup();
  await runAction("save");
}

// Start a new environment or open one, after asking when there are unsaved changes.
async function switchEnvironment(action, params, afterSwitch) {
  if (state.file.unsaved && !window.confirm(UNSAVED_WARNING)) {
    return;
  }

  const result = await runAction(action, params);
  if (result !== null) {
    afterSwitch();
  }
}

// The element the file menu's boxes hang from.
function fileAnchor() {
  return document.getElementById("file-anchor");
}
