// The right-click menu and the properties box for items in the top view.
// Right-clicking an item selects it and offers Properties and Delete.
// Right-clicking empty space offers the create modes for walls, windows and doors in the environment layer.
// Items outside the active layer can't be clicked at all (see view.js), so they get no menu.
// The editor also opens the properties box when an item is double-clicked.
// These only work in select mode.

import { runAction, state } from "./editor_state.js";
import { clearInvalid, closePopup, isPopupOpen, markInvalid, showMenu, showProperties, updateProperties } from "./popups.js";
import { kindOf, propertiesTitle, propertyFields } from "./properties.js";

// Connect the menus to the editor. The editor passes in how to find the item under the mouse,
// how to switch modes, how to delete the selection and how to redraw.
export function connectItemMenus(svg, { itemAt, setMode, deleteSelection, render }) {
  svg.addEventListener("contextmenu", (event) => {
    event.preventDefault();
    if (state.mode === "select") {
      showItemMenu(event, itemAt, setMode, deleteSelection, render);
    }
  });
}

// Show the right menu for what's under the mouse.
function showItemMenu(event, itemAt, setMode, deleteSelection, render) {
  const item = itemAt(event.clientX, event.clientY);
  const [x, y] = [event.clientX, event.clientY];

  // Empty space offers walls, windows and doors, which only the environment layer has.
  if (!item) {
    if (state.layers.active === "environment") {
      showMenu(x, y, [
        { label: "Wall", shortcut: "W", action: () => setMode("wall") },
        { label: "Window", shortcut: "N", action: () => setMode("window") },
        { label: "Door", shortcut: "D", action: () => setMode("door") },
      ]);
    }
    return;
  }

  state.selection = item.id;
  render();

  // The robot's start spot can't be deleted.
  const entries = [{ label: "Properties", action: () => openProperties(item.id, x, y) }];
  if (item.id !== "robot") {
    entries.push({ label: "Delete", shortcut: "Del", action: deleteSelection });
  }
  showMenu(x, y, entries);
}

// Open the properties box for an item at a screen position.
// Each changed field is sent right away; a refused value is marked with the reason.
// Changing what an object is attached to changes which fields it has, so the box is opened again.
export function openProperties(id, clientX, clientY) {
  state.propertiesFor = id;
  const title = propertiesTitle(state.layout, id);

  showProperties(clientX, clientY, title, propertyFields(state.layout, id), async (name, text, input) => {
    if (name === "anchor_kind") {
      if ((await runAction("set_anchor", { id, kind: text })) === null) {
        markInvalid(input, state.lastError);
        input.value = findObject(id).anchor_kind;
      } else {
        openProperties(id, clientX, clientY);
      }
      return;
    }

    const values = propertyValues(name, text);
    if (values === null) {
      markInvalid(input, "Enter a value like 3, 0.5 or [1.2, 0.8, 0.75]");
      return;
    }

    const result = await runAction("set_properties", { id, values });
    if (result === null) {
      markInvalid(input, state.lastError);
    } else {
      clearInvalid();
    }
  });
}

// Find a shown object by id.
function findObject(id) {
  return state.layout.objects.find((item) => item.id === id);
}

// Return the values to send for a changed field, or null when a setting isn't valid JSON.
// An object's prefab settings are named like "params.size" and sent together under "params".
function propertyValues(name, text) {
  if (!name.startsWith("params.")) {
    return { [name]: text };
  }

  try {
    return { params: { [name.slice("params.".length)]: JSON.parse(text) } };
  } catch {
    return null;
  }
}

// Show the latest values in the properties box, or close it when its item is gone.
export function refreshProperties() {
  if (!isPopupOpen() || !state.propertiesFor) {
    return;
  }

  if (kindOf(state.layout, state.propertiesFor)) {
    updateProperties(propertyFields(state.layout, state.propertiesFor));
  } else {
    closePopup();
  }
}
