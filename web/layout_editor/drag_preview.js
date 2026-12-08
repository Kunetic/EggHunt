// Works out what a dragged item would look like, for the preview shown during a drag.
// The server still decides the final result when the mouse is released (snapping, grid, limits);
// this is only the picture under the mouse.

const MIN_OPENING_WIDTH = 0.3; // Meters; only for the preview, the server has the real limit.

// Return a copy of the layout with the dragged item moved to follow the mouse.
// The item is a node, a wall, a door or window, one end of a door or window,
// an object, a volume or the robot's start spot, or the rotate handle of one of those.
// Objects resting on a dragged or turned object come along with it.
export function previewLayout(layout, item, startWorld, cursor) {
  if (item.kind === "node" || item.kind === "wall") {
    return movedNodes(layout, item, cursor[0] - startWorld[0], cursor[1] - startWorld[1]);
  }

  if (item.kind === "robot") {
    const [deltaX, deltaY] = [cursor[0] - startWorld[0], cursor[1] - startWorld[1]];
    return { ...layout, robot_start: { ...layout.robot_start, x: layout.robot_start.x + deltaX, y: layout.robot_start.y + deltaY } };
  }

  if (item.kind === "object") {
    const [deltaX, deltaY] = [cursor[0] - startWorld[0], cursor[1] - startWorld[1]];
    return changedObjects(layout, item.id, (thing) => shiftedObject(thing, deltaX, deltaY));
  }

  // A dragged or resized volume shows only its box; what it spawns is worked out again when it's dropped.
  if (item.kind === "volume" || item.kind === "volume-corner") {
    const [deltaX, deltaY] = [cursor[0] - startWorld[0], cursor[1] - startWorld[1]];
    const change = (volume) =>
      item.kind === "volume" ? shiftedVolume(volume, deltaX, deltaY) : resizedVolume(volume, Number(item.end), cursor);
    const volumes = layout.volumes.map((volume) => (volume.id === item.id ? change(volume) : volume));
    const spawned = layout.spawned.filter((thing) => thing.volume !== item.id);
    return { ...layout, volumes, spawned };
  }

  // The rotate handle turns the item so the handle points at the mouse.
  if (item.kind === "rotate" && item.id === "robot") {
    return { ...layout, robot_start: { ...layout.robot_start, rotation: angleTo(layout.robot_start, cursor) } };
  }
  if (item.kind === "rotate") {
    const turned = layout.objects.find((candidate) => candidate.id === item.id);
    const turn = angleTo(turned, cursor) - turned.rotation;
    return changedObjects(layout, item.id, (thing) => turnedObject(thing, turned, turn));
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

// Return a copy of the layout with an object, and everything resting on it, changed.
function changedObjects(layout, id, change) {
  const moving = restingOn(layout.objects, id);

  return { ...layout, objects: layout.objects.map((thing) => (moving.has(thing.id) ? change(thing) : thing)) };
}

// Return the ids of an object and every object resting on it, directly or through others.
function restingOn(objects, id) {
  const resting = new Set([id]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const thing of objects) {
      if (thing.anchor_kind === "object" && resting.has(thing.anchor.object) && !resting.has(thing.id)) {
        resting.add(thing.id);
        grew = true;
      }
    }
  }

  return resting;
}

// Return a volume shifted by a distance in meters.
function shiftedVolume(volume, deltaX, deltaY) {
  return { ...volume, outline: volume.outline.map(([x, y]) => [x + deltaX, y + deltaY]) };
}

// Return a volume with one corner of its outline dragged to the mouse, and the opposite corner left in place.
// The box stays turned the way it was, so the mouse is measured along the volume's own width and depth.
function resizedVolume(volume, corner, cursor) {
  const fixed = volume.outline[(corner + 2) % 4];
  const [cos, sin] = [Math.cos(volume.yaw), Math.sin(volume.yaw)];
  const [offsetX, offsetY] = [cursor[0] - fixed[0], cursor[1] - fixed[1]];
  const along = offsetX * cos + offsetY * sin;
  const across = -offsetX * sin + offsetY * cos;
  const at = (a, b) => [fixed[0] + a * cos - b * sin, fixed[1] + a * sin + b * cos];

  // Keep the corners in their order, so the handles stay on the same corners: a corner on the fixed corner's
  // side of the width keeps its place along the width, and the same goes for the depth.
  const [fixedX, fixedY] = CORNER_SIGNS[(corner + 2) % 4];
  const outline = CORNER_SIGNS.map(([x, y]) => at(x === fixedX ? 0 : along, y === fixedY ? 0 : across));

  return { ...volume, outline };
}

// Which way each outline corner lies from a volume's middle, along its width and its depth, as the server sends them.
const CORNER_SIGNS = [
  [-1, -1],
  [1, -1],
  [1, 1],
  [-1, 1],
];

// Return an object shifted by a distance in meters, outline and all.
function shiftedObject(thing, deltaX, deltaY) {
  const outline = thing.outline.map(([x, y]) => [x + deltaX, y + deltaY]);

  return { ...thing, x: thing.x + deltaX, y: thing.y + deltaY, outline };
}

// Return an object turned by an angle in degrees around another object's origin (or its own).
function turnedObject(thing, center, turn) {
  const angle = (turn * Math.PI) / 180;
  const around = ([x, y]) => [
    center.x + (x - center.x) * Math.cos(angle) - (y - center.y) * Math.sin(angle),
    center.y + (x - center.x) * Math.sin(angle) + (y - center.y) * Math.cos(angle),
  ];
  const [x, y] = around([thing.x, thing.y]);

  return { ...thing, x, y, rotation: thing.rotation + turn, outline: thing.outline.map(around) };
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
