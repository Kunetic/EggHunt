// The file menu, opened with the ☰ button at the right end of the toolbar above the top view:
// New layout, New task, Load, Save, Save as and Rename.
// The editor works on a preview; the real files only change on Save, so the menu
// warns before New or Load would throw away unsaved changes. The server does the work;
// this module only asks for names and shows the result.

import { fetchFiles } from "./api.js";
import { runAction, state } from "./editor_state.js";
import { closePopup, openPopup, placeOnScreen } from "./popups.js";

const MENU_GAP = 4; // Pixels between the ☰ button and the box below it, as for the Create menu.
const UNSAVED_WARNING = "There are unsaved changes. Throw them away?";

// Connect the ☰ button, Ctrl+S and Ctrl+Shift+S, and the warning when leaving the page.
// afterSwitch is called after New or Load, so the editor can fit the new file into view.
export function connectFileMenu(afterSwitch) {
  const button = document.getElementById("file-menu");
  button.addEventListener("click", (event) => {
    event.stopPropagation();
    showFileMenu(afterSwitch);
  });

  window.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      event.shiftKey ? askForName("Save as", "save_as") : save();
    }
  });

  // Browsers show their own question when a page with unsaved changes is closed.
  window.addEventListener("beforeunload", (event) => {
    if (state.file?.unsaved) {
      event.preventDefault();
    }
  });
}

// Show the file name in the toolbar, with a dot when there are unsaved changes.
export function showFileName() {
  const label = document.getElementById("file-name");
  const file = state.file;
  const name = file.name ?? `new ${file.kind}`;

  label.textContent = `${name} (${file.kind})${file.unsaved ? " •" : ""}`;
  label.title = file.unsaved ? "Unsaved changes" : "Saved";
  document.title = `${file.unsaved ? "• " : ""}${name} - layout editor`;
}

// Show the file menu below the ☰ button.
function showFileMenu(afterSwitch) {
  const box = openPopup("menu popup file-menu");

  addEntry(box, "New layout", () => switchFile("new_layout", {}, afterSwitch));
  addEntry(box, "New task for this layout", () => switchFile("new_task", {}, afterSwitch), !state.file.name && state.file.kind === "layout");
  addEntry(box, "Load…", () => showFileList(afterSwitch));
  addEntry(box, "Save", save, false, "Ctrl+S");
  addEntry(box, "Save as…", () => askForName("Save as", "save_as"), false, "Ctrl+Shift+S");
  addEntry(box, "Rename…", () => askForName("Rename", "rename"), !state.file.name);

  placeBelowButton(box);
}

// Show the layouts and tasks there are, to pick one to load.
async function showFileList(afterSwitch) {
  const files = await fetchFiles();
  const box = openPopup("menu popup file-menu");

  for (const [kind, heading] of [["layout", "Layouts"], ["task", "Tasks"]]) {
    const title = document.createElement("div");
    title.className = "menu-heading";
    title.textContent = heading;
    box.appendChild(title);

    const names = kind === "layout" ? files.layouts : files.tasks;
    for (const name of names) {
      addEntry(box, name, () => switchFile("open", { kind, name }, afterSwitch));
    }
  }

  placeBelowButton(box);
}

// Ask for a name for Save as or Rename, then send it. Enter sends, Esc cancels.
function askForName(title, action) {
  if (action === "rename" && !state.file.name) {
    return;
  }

  const box = openPopup("properties popup file-name-box");
  const heading = document.createElement("h3");
  heading.textContent = `${title} ${state.file.kind}`;
  box.appendChild(heading);

  const input = document.createElement("input");
  input.type = "text";
  input.value = state.file.name ?? "";
  input.placeholder = "name";
  box.appendChild(input);

  const message = document.createElement("div");
  message.className = "message";
  box.appendChild(message);

  input.addEventListener("keydown", async (event) => {
    if (event.key !== "Enter") {
      return;
    }

    const result = await runAction(action, { name: input.value.trim() });
    if (result === null) {
      message.textContent = state.lastError;
      input.classList.add("invalid");
      return;
    }

    closePopup();
    reportRename(result);
  });

  placeBelowButton(box);
  input.focus();
  input.select();
}

// Save the open file; a file that was never saved asks for a name first.
async function save() {
  if (!state.file.name) {
    askForName("Save as", "save_as");
    return;
  }

  closePopup();
  await runAction("save");
}

// Start a new file or load one, after asking when there are unsaved changes.
async function switchFile(action, params, afterSwitch) {
  if (state.file.unsaved && !window.confirm(UNSAVED_WARNING)) {
    return;
  }

  const result = await runAction(action, params);
  if (result !== null) {
    afterSwitch();
  }
}

// After renaming a layout, tell which tasks were changed to keep using it.
function reportRename(result) {
  const statusLine = document.getElementById("status");
  if (result.changed_tasks?.length) {
    statusLine.textContent = `Tasks now using the renamed layout: ${result.changed_tasks.join(", ")}`;
  }
}

// Add a menu entry; a disabled one is shown but does nothing.
function addEntry(box, label, action, disabled = false, shortcut = "") {
  const button = document.createElement("button");
  button.innerHTML = shortcut ? `${label} <kbd>${shortcut}</kbd>` : label;
  button.disabled = disabled;
  button.addEventListener("click", () => {
    closePopup();
    action();
  });
  box.appendChild(button);
}

// Put a box right below the ☰ button, its left edge lined up with the button's, like the Create menu.
function placeBelowButton(box) {
  const bounds = document.getElementById("file-menu").getBoundingClientRect();
  placeOnScreen(box, bounds.left, bounds.bottom + MENU_GAP);
}
