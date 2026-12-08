// Describes which properties the properties box shows for each kind of item.
// Only the labels and current values live here; the server decides what's allowed.

// Return what kind of item an id belongs to: "robot", "node", "wall", "opening", "object" or "volume".
export function kindOf(layout, id) {
  if (id === "robot") return layout.robot_start ? "robot" : null;
  if (layout.nodes.some((node) => node.id === id)) return "node";
  if (layout.walls.some((wall) => wall.id === id)) return "wall";
  if (layout.openings.some((opening) => opening.id === id)) return "opening";
  if (layout.objects.some((item) => item.id === id)) return "object";
  if (layout.volumes.some((volume) => volume.id === id)) return "volume";

  return null;
}

// Return the title shown at the top of the properties box, like "Window: 'window2'".
// Doors and windows are named by their type, objects by their prefab, like "Table: 'table1'".
export function propertiesTitle(layout, id) {
  const kind = kindOf(layout, id);
  if (kind === "robot") return "Robot start";
  if (kind === "opening") return `${capitalize(findById(layout.openings, id).type)}: '${id}'`;
  if (kind === "volume") {
    const part = findById(layout.volumes, id).part === "task" ? " (task)" : "";
    return `Volume: '${id}'${part}`;
  }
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
    if (opening.type === "window") {
      return [...fields, field("sill", "Sill height", opening.sill, "m")];
    }
    return [...fields, ...leafFields(opening)];
  }

  if (kind === "object") {
    return objectFields(layout, findById(layout.objects, id));
  }

  if (kind === "volume") {
    return volumeFields(layout, findById(layout.volumes, id));
  }

  const start = layout.robot_start;
  return [field("x", "X", start.x, "m"), field("y", "Y", start.y, "m"), field("rotation", "Rotation", start.rotation, "°")];
}

// What an object or volume can be anchored to, as [kind, label] pairs for the Anchor list.
const ANCHOR_CHOICES = [
  ["free", "None (free)"],
  ["floor", "Floor"],
  ["wall", "Wall"],
  ["ceiling", "Ceiling"],
  ["object", "Object"],
];

// Return an object's fields: what it's attached to, where it is relative to that, then its prefab's settings.
// Settings can be any JSON value, like 3 drawers or a [width, depth, height] size, so they're edited as text.
function objectFields(layout, item) {
  const fields = [{ ...field("anchor_kind", "Anchor", item.anchor_kind, ""), choices: ANCHOR_CHOICES }];
  fields.push(...anchorFields(layout, item.anchor_kind, item.anchor));

  const settings = Object.entries(item.params).map(([name, value]) => ({
    ...field(`params.${name}`, capitalize(name), formatSetting(value), ""),
    text: true,
  }));

  return [...fields, ...settings];
}

// Return a volume's fields: what it's attached to and where, its size, then the rules for filling it.
// A volume that fills its slot shows the slot's size; changing it gives the volume its own size.
// Prefabs and count are JSON, like {"egg": 1, "mug": 2} and [1, 3].
function volumeFields(layout, volume) {
  const [width, depth, height] = volume.size ?? volume.slot_size;
  const fields = [
    { ...field("anchor_kind", "Anchor", volume.anchor_kind, ""), choices: ANCHOR_CHOICES },
    ...anchorFields(layout, volume.anchor_kind, volume.anchor).map(asBottom),
    field("width", "Width", width, "m"),
    field("depth", "Depth", depth, "m"),
    field("height", "Height", height, "m"),
    { ...field("prefabs", "Prefabs", formatChances(volume.prefabs), ""), text: true },
    { ...field("count", "Count", formatSetting(volume.count), ""), text: true },
    field("spacing", "Spacing", volume.spacing, "m"),
    { ...field("random_turn", "Random turn", String(volume.random_turn), ""), choices: YES_NO },
  ];
  return fields;
}

// Show prefab chances as JSON with a space after each colon and comma, like {"egg": 1, "mug": 2}.
function formatChances(chances) {
  return `{${Object.entries(chances).map(([name, chance]) => `${JSON.stringify(name)}: ${chance}`).join(", ")}}`;
}

// A wall anchor's height is how high the volume's bottom is; it's sent as "bottom", apart from the volume's height.
function asBottom(item) {
  return item.name === "height" ? field("bottom", "Bottom", item.value, "m") : item;
}

// A door's type: no leaf, or a left- or right-handed one. Facing the door from the side it opens toward,
// a left-handed door has its hinges on the left. It opens to the left or right side of the wall, seen from
// the wall's start; the top view draws the leaf and its swing, so trying one shows which is which.
const DOOR_TYPES = [
  ["none", "None"],
  ["left_handed", "Left-handed"],
  ["right_handed", "Right-handed"],
];
const SWING_CHOICES = [
  ["left", "Left side of wall"],
  ["right", "Right side of wall"],
];
const DOOR_STATES = [
  ["closed", "Closed"],
  ["ajar", "Ajar"],
  ["open", "Open"],
];

// Return a door's leaf fields; which way it opens and its initial state only matter once it has a leaf.
function leafFields(opening) {
  const type = { ...field("leaf", "Door type", opening.leaf, ""), choices: DOOR_TYPES };
  if (opening.leaf === "none") {
    return [type];
  }

  return [
    type,
    { ...field("swing", "Opens to", opening.swing, ""), choices: SWING_CHOICES },
    { ...field("initial_state", "Initial state", opening.initial_state, ""), choices: DOOR_STATES },
  ];
}

const YES_NO = [
  ["true", "Yes"],
  ["false", "No"],
];

// Return the fields of an object's anchor, which depend on what it's attached to.
function anchorFields(layout, kind, anchor) {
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
    return [readOnly("object", "On", anchor.object), ...slotField(layout, anchor), ...spot, rotation];
  }

  return [...spot, rotation];
}

// Return the Slot choice for something resting on an object: which of the object's slots it's in,
// like its top or one of its drawers. Choosing another slot puts it in that slot's middle.
function slotField(layout, anchor) {
  const host = findById(layout.objects, anchor.object);
  if (!host?.slots.length) return [];
  return [{ ...field("slot", "Slot", anchor.slot, ""), choices: host.slots.map((slot) => [slot, slot]) }];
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
