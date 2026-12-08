// The file menu, opened with the ☰ button at the right end of the toolbar above the top view:
// New layout, New task, Load, Save, Save as and Rename.
// The editor works on a preview; the real files only change on Save, so the menu
// warns before New or Load would throw away unsaved changes. The server does the work;
// this module only asks for names and shows the result.

import { fetchFiles } from "./api.js";
import { runAction, state } from "./editor_state.js";
import { closePopup, openPopup } from "./popups.js";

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
  const box = openFileBox("menu");

  addEntry(box, "New layout", () => switchFile("new_layout", {}, afterSwitch));
  addEntry(box, "New task for this layout", () => switchFile("new_task", {}, afterSwitch), !state.file.name && state.file.kind === "layout");
  addEntry(box, "Load…", () => showFileList(afterSwitch));
  addEntry(box, "Save", save, false, "Ctrl+S");
  addEntry(box, "Save as…", () => askForName("save_as"), false, "Ctrl+Shift+S");
  addEntry(box, "Rename…", () => askForName("rename"), !state.file.name);

}

// Show the layouts and tasks there are, to pick one to load.
async function showFileList(afterSwitch) {
  const files = await fetchFiles();
  const box = openFileBox("menu");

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

}

// Ask for a name for Save as or Rename, then send it with the main button (Save or Rename) or Enter.
// Cancel or Esc closes the box without doing anything.
function askForName(action) {
  if (action === "rename" && !state.file.name) {
    return;
  }

  const kind = state.file.kind;
  const box = openFileBox("properties file-name-box");
  const heading = document.createElement("h3");
  heading.textContent = action === "rename" ? `Rename ${kind}` : `Save ${kind} as`;
  box.appendChild(heading);

  const input = document.createElement("input");
  input.type = "text";
  input.value = state.file.name ?? "";
  input.placeholder = `${kind} name`;
  box.appendChild(input);

  const message = document.createElement("div");
  message.className = "message";
  box.appendChild(message);

  // Send the name; a refused name stays in the box with the reason below it.
  const send = async () => {
    const result = await runAction(action, { name: input.value.trim() });
    if (result === null) {
      message.textContent = state.lastError;
      input.classList.add("invalid");
      return;
    }

    closePopup();
    reportRename(result);
  };

  const buttons = document.createElement("div");
  buttons.className = "dialog-buttons";
  buttons.append(dialogButton("Cancel", closePopup), dialogButton(action === "rename" ? "Rename" : "Save", send, true));
  box.appendChild(buttons);

  input.addEventListener("keydown", (event) => event.key === "Enter" && send());
  input.focus();
  input.select();
}

// Make a button for the bottom row of a box; the main one stands out.
function dialogButton(label, action, main = false) {
  const button = document.createElement("button");
  button.textContent = label;
  button.classList.toggle("main", main);
  button.addEventListener("click", action);

  return button;
}

// Save the open file; a file that was never saved asks for a name first.
async function save() {
  if (!state.file.name) {
    askForName("save_as");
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

// Open a box right below the ☰ button, its right edge lined up with the button's,
// so it stays over the top view. The page's styles place it, like the Create menu.
function openFileBox(className) {
  return openPopup(`${className} file-box`, document.getElementById("file-anchor"));
}
