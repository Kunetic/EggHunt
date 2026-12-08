// The right-click menu and the properties box for items in the top view.
// Right-clicking an item selects it and offers Properties and Delete; an object with slots, like a table's top,
// also offers to fill them with a volume, and a volume offers Reseed, which spawns something new.
// Right-clicking empty space offers the create modes: walls, windows and doors in the environment layer,
// and volumes in both. In a task's layer, the environment's objects are locked, but their slots can still
// be filled with task volumes from the menu of the empty space over them, like eggs on a table.
// Items outside the active layer can't be clicked at all (see view.js), so they get no menu of their own.
// The editor also opens the properties box when an item is double-clicked.
// These only work in select mode.

import { runAction, state } from "./editor_state.js";
import { clearInvalid, closePopup, isPopupOpen, markInvalid, showMenu, showProperties, updateProperties } from "./popups.js";
import { kindOf, propertiesTitle, propertyFields } from "./properties.js";

// Connect the menus to the editor. The editor passes in how to find the item and the world spot under the mouse,
// how to switch modes, how to delete the selection and how to redraw.
export function connectItemMenus(svg, { itemAt, worldAt, setMode, deleteSelection, render }) {
  svg.addEventListener("contextmenu", (event) => {
    event.preventDefault();
    if (state.mode === "select") {
      showItemMenu(event, { itemAt, worldAt, setMode, deleteSelection, render });
    }
  });
}

// Show the right menu for what's under the mouse.
function showItemMenu(event, { itemAt, worldAt, setMode, deleteSelection, render }) {
  const item = itemAt(event.clientX, event.clientY);
  const [x, y] = [event.clientX, event.clientY];
  const select = (id) => {
    state.selection = id;
    render();
  };

  if (!item) {
    const entries = [];
    if (state.layers.active === "environment") {
      entries.push(
        { label: "Wall", shortcut: "W", action: () => setMode("wall") },
        { label: "Window", shortcut: "N", action: () => setMode("window") },
        { label: "Door", shortcut: "D", action: () => setMode("door") },
      );
    } else {
      // The environment's objects under the mouse, whose slots a task volume can fill.
      for (const host of objectsAt(worldAt(event), "layout")) {
        entries.push(...fillEntries(host, select, `${host.id}'s `));
      }
    }
    entries.push({ label: "Volume", shortcut: "V", action: () => setMode("volume") });
    entries.push(...reseedEntries());
    showMenu(x, y, entries);
    return;
  }

  select(item.id);
  const entries = [{ label: "Properties", action: () => openProperties(item.id, x, y) }];
  if (kindOf(state.layout, item.id) === "object") {
    entries.push(...fillEntries(findItem(item.id), select, ""));
  }
  if (kindOf(state.layout, item.id) === "volume") {
    entries.push(...reseedEntries());
  }

  // The robot's start spot can't be deleted.
  if (item.id !== "robot") {
    entries.push({ label: "Delete", shortcut: "Del", action: deleteSelection });
  }
  showMenu(x, y, entries);
}

// Return menu entries that fill an object's slots with a volume, one per slot and one for all of them.
// The new volume is selected. prefix names the object when it isn't the one clicked, like "table1's ".
function fillEntries(host, select, prefix) {
  const fill = (slot) => async () => {
    const result = await runAction("fill_slot", { object: host.id, slot });
    if (result) {
      select(result.id);
    }
  };

  const entries = host.slots.map((slot) => ({ label: `Fill ${prefix}${slot} with a volume`, action: fill(slot) }));
  if (host.slots.length > 1) {
    entries.push({ label: `Fill all of ${prefix}slots`, action: fill(host.slots) });
  }

  return entries;
}

// Return the Reseed entry when the active layer has volumes: a new seed makes them spawn something new.
function reseedEntries() {
  const part = state.layers.active === "task" ? "task" : "layout";
  const hasVolumes = state.layout.volumes.some((volume) => volume.part === part);

  return hasVolumes ? [{ label: "Reseed volumes", action: () => runAction("reseed") }] : [];
}

// Return the objects of a part ("layout" or "task") whose outline holds a world spot, the highest first.
function objectsAt([x, y], part) {
  return state.layout.objects
    .filter((thing) => thing.part === part && thing.slots.length && holds(thing.outline, x, y))
    .toSorted((first, second) => second.pose.z - first.pose.z);
}

// Tell whether a polygon, given by its corners, holds a point.
function holds(corners, x, y) {
  let inside = false;
  for (let i = 0, j = corners.length - 1; i < corners.length; j = i++) {
    const [xi, yi] = corners[i];
    const [xj, yj] = corners[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) {
      inside = !inside;
    }
  }

  return inside;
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
        input.value = findItem(id).anchor_kind;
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

// Find a shown object or volume by id.
function findItem(id) {
  return [...state.layout.objects, ...state.layout.volumes].find((item) => item.id === id);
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
