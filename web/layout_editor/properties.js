// Describes which properties the properties box shows for each kind of item.
// Only the labels and current values live here; the server decides what's allowed.

// Return what kind of item an id belongs to: "robot", "node", "wall", "opening" or "object".
export function kindOf(layout, id) {
  if (id === "robot") return layout.robot_start ? "robot" : null;
  if (layout.nodes.some((node) => node.id === id)) return "node";
  if (layout.walls.some((wall) => wall.id === id)) return "wall";
  if (layout.openings.some((opening) => opening.id === id)) return "opening";
  if (layout.objects.some((item) => item.id === id)) return "object";

  return null;
}

// Return the title shown at the top of the properties box, like "Window: 'window2'".
// Doors and windows are named by their type, objects by their prefab, like "Table: 'table1'".
export function propertiesTitle(layout, id) {
  const kind = kindOf(layout, id);
  if (kind === "robot") return "Robot start";
  if (kind === "opening") return `${capitalize(findById(layout.openings, id).type)}: '${id}'`;
  if (kind === "object") {
    const item = findById(layout.objects, id);
    const part = item.part === "task" ? " (task)" : "";
    return `${capitalize(item.prefab)}: '${id}'${part}`;
  }

  return `${capitalize(kind)}: '${id}'`;
}

// Return the fields to show for an item: name, label, value, unit, and whether it's read-only.
export function propertyFields(layout, id) {
  const kind = kindOf(layout, id);

  if (kind === "node") {
    const node = findById(layout.nodes, id);
    return [field("x", "X", node.x, "m"), field("y", "Y", node.y, "m")];
  }

  if (kind === "wall") {
    const wall = findById(layout.walls, id);
    return [
      field("thickness", "Thickness", wall.thickness, "m"),
      field("height", "Height", wall.height, "m"),
      { ...field("length", "Length", wallLength(layout, wall), "m"), readOnly: true },
    ];
  }

  if (kind === "opening") {
    const opening = findById(layout.openings, id);
    const fields = [
      field("offset", "From wall start", opening.offset, "m"),
      field("width", "Width", opening.width, "m"),
      field("height", "Height", opening.height, "m"),
    ];
    return opening.type === "window" ? [...fields, field("sill", "Sill height", opening.sill, "m")] : fields;
  }

  if (kind === "object") {
    return objectFields(findById(layout.objects, id));
  }

  const start = layout.robot_start;
  return [field("x", "X", start.x, "m"), field("y", "Y", start.y, "m"), field("rotation", "Rotation", start.rotation, "°")];
}

// What an object can be attached to, as [kind, label] pairs for the "Attached to" list.
const ANCHOR_CHOICES = [
  ["floor", "Floor"],
  ["wall", "Wall"],
  ["ceiling", "Ceiling"],
  ["object", "Object"],
  ["free", "Nothing (free)"],
];

// Return an object's fields: what it's attached to, where it is relative to that, then its prefab's settings.
// Settings can be any JSON value, like 3 drawers or a [width, depth, height] size, so they're edited as text.
function objectFields(item) {
  const fields = [{ ...field("anchor_kind", "Attached to", item.anchor_kind, ""), choices: ANCHOR_CHOICES }];
  fields.push(...anchorFields(item.anchor_kind, item.anchor));

  const settings = Object.entries(item.params).map(([name, value]) => ({
    ...field(`params.${name}`, capitalize(name), formatSetting(value), ""),
    text: true,
  }));

  return [...fields, ...settings];
}

// Return the fields of an object's anchor, which depend on what it's attached to.
function anchorFields(kind, anchor) {
  const spot = [field("x", "X", anchor.x, "m"), field("y", "Y", anchor.y, "m")];
  const rotation = field("rotation", "Rotation", anchor.rotation, "°");

  if (kind === "wall") {
    return [
      readOnly("wall", "Against", `${anchor.wall} (${anchor.side})`),
      field("along", "Along wall", anchor.along, "m"),
      field("height", "Height", anchor.height, "m"),
      field("gap", "Gap", anchor.gap, "m"),
    ];
  }
  if (kind === "ceiling") {
    return [...spot, rotation, field("gap", "Below ceiling", anchor.gap, "m")];
  }
  if (kind === "free") {
    return [...spot, field("z", "Height", anchor.z, "m"), rotation];
  }
  if (kind === "object") {
    const on = anchor.slot ? `${anchor.object} (${anchor.slot})` : anchor.object;
    return [readOnly("object", "On", on), ...spot, rotation];
  }

  return [...spot, rotation];
}

// Show a setting as JSON, with a space after each comma of a list, like [0.8, 0.45, 0.9].
function formatSetting(value) {
  return Array.isArray(value) ? `[${value.map((part) => JSON.stringify(part)).join(", ")}]` : JSON.stringify(value);
}

// Build a field that's shown but can't be changed.
function readOnly(name, label, value) {
  return { ...field(name, label, value, ""), readOnly: true };
}

// Build one field description.
function field(name, label, value, unit) {
  return { name, label, value, unit };
}

// Return the length of a wall in meters.
function wallLength(layout, wall) {
  const start = findById(layout.nodes, wall.start);
  const end = findById(layout.nodes, wall.end);

  return Math.hypot(end.x - start.x, end.y - start.y);
}

// Find the item with an id in a list.
function findById(items, id) {
  return items.find((item) => item.id === id);
}

// Make the first letter a capital.
function capitalize(text) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
