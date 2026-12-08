// Small floating boxes: the right-click menu, the properties box and the file menu.
// Only one is open at a time. Clicking anywhere outside it closes it.
// Changes in the properties box are sent right away, so closing it never loses anything.

// The properties box opens this many pixels right of the mouse, so it doesn't cover the clicked item.
const PROPERTIES_SHIFT = 20;

let openBox = null;

// Close the open menu or properties box, if any.
export function closePopup() {
  openBox?.remove();
  openBox = null;
}

// Tell whether a menu or properties box is open.
export function isPopupOpen() {
  return openBox !== null;
}

// Show a menu at a screen position. Each entry has a label, an optional shortcut and an action.
export function showMenu(clientX, clientY, entries) {
  const box = openPopup("menu popup");

  for (const entry of entries) {
    const button = document.createElement("button");
    button.innerHTML = entry.shortcut ? `${entry.label} <kbd>${entry.shortcut}</kbd>` : entry.label;
    button.addEventListener("click", () => {
      closePopup();
      entry.action();
    });
    box.appendChild(button);
  }

  placeOnScreen(box, clientX, clientY);
}

// Show the properties box at a screen position.
// Each field has a name, label, value and unit; read-only fields can't be edited,
// text fields take any text instead of a number, and fields with choices are a drop-down list.
// When a field is changed, onChange(name, text, input) is called.
export function showProperties(clientX, clientY, title, fields, onChange) {
  const box = openPopup("properties popup");

  // The title doubles as a handle for dragging the box out of the way.
  const heading = document.createElement("h3");
  heading.textContent = title;
  heading.title = "Drag to move";
  makeDraggable(box, heading);
  box.appendChild(heading);

  // One row per field: label, number or text box, unit.
  const table = document.createElement("table");
  for (const field of fields) {
    const row = table.insertRow();
    row.insertCell().textContent = field.label;

    const input = field.choices ? choiceList(field) : inputField(field);
    input.name = field.name;
    input.addEventListener("change", () => onChange(field.name, input.value, input));
    row.insertCell().appendChild(input);

    row.insertCell().textContent = field.unit;
  }
  box.appendChild(table);

  // A line for the reason a value was refused.
  const message = document.createElement("div");
  message.className = "message";
  box.appendChild(message);

  placeOnScreen(box, clientX + PROPERTIES_SHIFT, clientY);
}

// Make a text or number field. Read-only fields are plain text, so they don't show up/down arrows.
function inputField(field) {
  const input = document.createElement("input");
  input.type = field.readOnly || field.text ? "text" : "number";
  input.step = field.unit === "°" ? "5" : "0.05";
  input.readOnly = Boolean(field.readOnly);
  input.value = formatValue(field.value);
  input.addEventListener("keydown", (event) => event.key === "Enter" && input.blur());

  return input;
}

// Make a drop-down list of a field's choices, each a [value, label] pair.
function choiceList(field) {
  const list = document.createElement("select");
  for (const [value, label] of field.choices) {
    list.add(new Option(label, value, false, value === field.value));
  }

  return list;
}

// Show the latest values in the properties box, leaving the field being typed in alone.
export function updateProperties(fields) {
  if (!openBox?.classList.contains("properties")) {
    return;
  }

  for (const field of fields) {
    const input = openBox.querySelector(`[name="${field.name}"]`);
    if (input && input !== document.activeElement) {
      input.value = formatValue(field.value);
    }
  }
}

// Mark a field as refused and show why; any other field's earlier mark is cleared.
export function markInvalid(input, reason) {
  openBox?.querySelectorAll("input").forEach((other) => other.classList.remove("invalid"));
  input?.classList.add("invalid");
  if (openBox) {
    openBox.querySelector(".message").textContent = reason;
  }
}

// Clear all refusal marks in the properties box.
export function clearInvalid() {
  openBox?.querySelectorAll("input").forEach((input) => input.classList.remove("invalid"));
  openBox?.querySelector(".message")?.replaceChildren();
}

// Open a box hanging below a toolbar button's anchor, lined up with its left or right edge.
// The anchor is the element around the button; the page's styles place the box, like the Create menu.
export function openDropBox(anchor, align, className) {
  return openPopup(`${className} drop-box align-${align}`, anchor);
}

// Ask for a name in a box below a toolbar button: a text field, Cancel and a main button like Save.
// Enter presses the main button and Esc or Cancel closes the box. send(name) does the work and
// returns null when it worked, or the reason it was refused, which is shown under the field.
export function askName(anchor, align, { title, value, placeholder, buttonLabel, send }) {
  const box = openDropBox(anchor, align, "properties name-box");
  const heading = document.createElement("h3");
  heading.textContent = title;
  box.appendChild(heading);

  const input = document.createElement("input");
  input.type = "text";
  input.value = value;
  input.placeholder = placeholder;
  box.appendChild(input);

  const message = document.createElement("div");
  message.className = "message";
  box.appendChild(message);

  const submit = async () => {
    const reason = await send(input.value.trim());
    if (reason === null) {
      closePopup();
    } else {
      message.textContent = reason;
      input.classList.add("invalid");
    }
  };

  const buttons = document.createElement("div");
  buttons.className = "dialog-buttons";
  buttons.append(dialogButton("Cancel", closePopup), dialogButton(buttonLabel, submit, true));
  box.appendChild(buttons);

  input.addEventListener("keydown", (event) => event.key === "Enter" && submit());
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

// Add an entry to a menu box: a label, an optional shortcut, and an action run after the box closes.
// A disabled entry is shown but does nothing; a checked one gets a mark.
export function addMenuEntry(box, label, action, { disabled = false, checked = false, shortcut = "", title = "" } = {}) {
  const button = document.createElement("button");
  button.innerHTML = shortcut ? `${label} <kbd>${shortcut}</kbd>` : label;
  button.disabled = disabled;
  button.title = title;
  button.classList.toggle("checked", checked);
  button.addEventListener("click", () => {
    closePopup();
    action();
  });
  box.appendChild(button);

  return button;
}

// Add a heading or a dividing line to a menu box.
export function addMenuHeading(box, text = "") {
  const heading = document.createElement("div");
  heading.className = "menu-heading";
  heading.textContent = text;
  box.appendChild(heading);
}

// Replace any open box with a new, empty one, added to the page or to another element.
export function openPopup(className, parent = document.body) {
  closePopup();
  openBox = document.createElement("div");
  openBox.className = className;
  parent.appendChild(openBox);

  return openBox;
}

// Let a box be moved by dragging its handle.
function makeDraggable(box, handle) {
  handle.addEventListener("pointerdown", (event) => {
    const grabX = event.clientX - box.offsetLeft;
    const grabY = event.clientY - box.offsetTop;
    handle.setPointerCapture(event.pointerId);

    // Follow the mouse until the button is released.
    const follow = (moveEvent) => {
      box.style.left = `${moveEvent.clientX - grabX}px`;
      box.style.top = `${moveEvent.clientY - grabY}px`;
    };
    handle.addEventListener("pointermove", follow);
    handle.addEventListener("pointerup", () => handle.removeEventListener("pointermove", follow), { once: true });
  });
}

// Put a box at a screen position, moved inward when it would stick out of the window.
function placeOnScreen(box, clientX, clientY) {
  const { width, height } = box.getBoundingClientRect();
  box.style.left = `${Math.min(clientX, window.innerWidth - width - 8)}px`;
  box.style.top = `${Math.min(clientY, window.innerHeight - height - 8)}px`;
}

// Show numbers with at most three decimals, and text as it is.
function formatValue(value) {
  return typeof value === "number" ? String(Math.round(value * 1000) / 1000) : value;
}

// Clicking outside the open box closes it.
document.addEventListener(
  "pointerdown",
  (event) => {
    if (openBox && !openBox.contains(event.target)) {
      closePopup();
    }
  },
  true,
);
