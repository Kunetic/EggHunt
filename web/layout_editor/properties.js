// Describes which properties the properties box shows for each kind of item.
// Only the labels and current values live here; the server decides what's allowed.

// Return what kind of item an id belongs to: "robot", "node", "wall", "opening" or "furniture".
export function kindOf(layout, id) {
  if (id === "robot") return layout.robot_start ? "robot" : null;
  if (layout.nodes.some((node) => node.id === id)) return "node";
  if (layout.walls.some((wall) => wall.id === id)) return "wall";
  if (layout.openings.some((opening) => opening.id === id)) return "opening";
  if (layout.furniture.some((piece) => piece.id === id)) return "furniture";

  return null;
}

// Return the title shown at the top of the properties box, like "Window: 'window2'".
// Doors, windows and furniture are named by their type, like "Table: 'table1'".
export function propertiesTitle(layout, id) {
  const kind = kindOf(layout, id);
  if (kind === "robot") return "Robot start";
  if (kind === "opening") return `${capitalize(findById(layout.openings, id).type)}: '${id}'`;
  if (kind === "furniture") return `${capitalize(findById(layout.furniture, id).type)}: '${id}'`;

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

  if (kind === "furniture") {
    const piece = findById(layout.furniture, id);
    const [width, depth, height] = piece.size;
    return [
      field("x", "X", piece.x, "m"),
      field("y", "Y", piece.y, "m"),
      field("rotation", "Rotation", piece.rotation, "°"),
      field("width", "Width", width, "m"),
      field("depth", "Depth", depth, "m"),
      field("height", "Height", height, "m"),
    ];
  }

  const start = layout.robot_start;
  return [field("x", "X", start.x, "m"), field("y", "Y", start.y, "m"), field("rotation", "Rotation", start.rotation, "°")];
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
