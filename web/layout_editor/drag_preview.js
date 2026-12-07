// Works out what a dragged item would look like, for the preview shown during a drag.
// The server still decides the final result when the mouse is released (snapping, grid, limits);
// this is only the picture under the mouse.

const MIN_OPENING_WIDTH = 0.3; // Meters; only for the preview, the server has the real limit.

// Return a copy of the layout with the dragged item moved to follow the mouse.
// The item is a node, a wall, a door or window, one end of a door or window,
// a piece of furniture or the robot's start spot, or the rotate handle of one of those.
export function previewLayout(layout, item, startWorld, cursor) {
  if (item.kind === "node" || item.kind === "wall") {
    return movedNodes(layout, item, cursor[0] - startWorld[0], cursor[1] - startWorld[1]);
  }

  if (item.kind === "furniture" || item.kind === "robot") {
    const [deltaX, deltaY] = [cursor[0] - startWorld[0], cursor[1] - startWorld[1]];
    return changedItem(layout, item.id, (thing) => ({ ...thing, x: thing.x + deltaX, y: thing.y + deltaY }));
  }

  // The rotate handle turns the item so the handle points at the mouse.
  if (item.kind === "rotate") {
    return changedItem(layout, item.id, (thing) => ({ ...thing, rotation: angleTo(thing, cursor) }));
  }

  const opening = layout.openings.find((candidate) => candidate.id === item.id);
  const frame = wallFrame(layout, opening.wall);
  const changed =
    item.kind === "opening"
      ? slidOpening(opening, frame, along(frame, cursor) - along(frame, startWorld))
      : resizedOpening(opening, frame, item.end, along(frame, cursor));

  return { ...layout, openings: layout.openings.map((other) => (other.id === opening.id ? changed : other)) };
}

// Return a door or window slid along its wall, kept inside the wall.
function slidOpening(opening, frame, shift) {
  const offset = clamp(opening.offset + shift, 0, frame.length - opening.width);

  return { ...opening, offset };
}

// Return a door or window with one end moved to a spot along its wall.
function resizedOpening(opening, frame, end, position) {
  const spot = clamp(position, 0, frame.length);
  const near = end === "near" ? Math.min(spot, opening.offset + opening.width - MIN_OPENING_WIDTH) : opening.offset;
  const far = end === "far" ? Math.max(spot, opening.offset + MIN_OPENING_WIDTH) : opening.offset + opening.width;

  return { ...opening, offset: near, width: far - near };
}

// Return a copy of the layout with a node, or both nodes of a wall, shifted.
function movedNodes(layout, item, deltaX, deltaY) {
  const wall = layout.walls.find((candidate) => candidate.id === item.id);
  const moving = item.kind === "node" ? [item.id] : [wall.start, wall.end];

  const nodes = layout.nodes.map((node) =>
    moving.includes(node.id) ? { ...node, x: node.x + deltaX, y: node.y + deltaY } : node,
  );

  return { ...layout, nodes };
}

// Return a copy of the layout with a piece of furniture or the robot's start spot changed.
function changedItem(layout, id, change) {
  if (id === "robot") {
    return { ...layout, robot_start: change(layout.robot_start) };
  }

  return { ...layout, furniture: layout.furniture.map((piece) => (piece.id === id ? change(piece) : piece)) };
}

// Return the angle in degrees from an item's center to a point.
function angleTo(item, [x, y]) {
  return (Math.atan2(y - item.y, x - item.x) * 180) / Math.PI;
}

// Describe a wall by its start point, its direction (one meter long) and its length.
function wallFrame(layout, wallId) {
  const wall = layout.walls.find((candidate) => candidate.id === wallId);
  const start = layout.nodes.find((node) => node.id === wall.start);
  const end = layout.nodes.find((node) => node.id === wall.end);
  const length = Math.hypot(end.x - start.x, end.y - start.y);

  return { start: [start.x, start.y], direction: [(end.x - start.x) / length, (end.y - start.y) / length], length };
}

// Return how far along a wall the spot closest to a point is, in meters from the wall's start.
function along(frame, [x, y]) {
  return (x - frame.start[0]) * frame.direction[0] + (y - frame.start[1]) * frame.direction[1];
}

// Keep a value between a lowest and a highest value.
function clamp(value, lowest, highest) {
  return Math.min(Math.max(value, lowest), highest);
}
