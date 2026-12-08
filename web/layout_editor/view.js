// Draws a layout in top view as SVG, and handles panning and zooming.
// The environment and the shown task are drawn as two layers, the task on top. The layer that's not
// being edited is faded and locked as a whole: it's shown, but can't be clicked.
// World coordinates are meters with y pointing up.
// Screen coordinates are pixels inside the SVG with y pointing down.

const SVG_NS = "http://www.w3.org/2000/svg";
const MIN_WALL_PIXELS = 6; // Thin walls stay wide enough to click.
const ROBOT_RADIUS = 0.17; // Meters; roughly Stretch's footprint.
const MIN_SCALE = 10; // Pixels per meter.
const MAX_SCALE = 1000;
const FIT_MARGIN = 1.0; // Meters of space around the layout when fitting it into view.
const ROTATE_GAP = 10; // Pixels between an item's edge and the start of its rotate handle's line.
const ROTATE_LENGTH = 40; // Pixels from the start of the line to the handle's circle.
const ROTATE_RADIUS = 6; // Pixels.
const OBJECT_DOT_RADIUS = 4; // Pixels; a dot at each object's origin, so even an egg can be grabbed.

// A selected volume gets a handle on each of its outline's four corners. Corners 1 and 3 lie bottom right and top left
// when the volume isn't turned, so their resize cursor runs that way; corners 0 and 2 get the other diagonal.
const VOLUME_HANDLE_CORNERS = [0, 1, 2, 3];
const VOLUME_HANDLE_CURSORS = ["nesw-resize", "nwse-resize", "nesw-resize", "nwse-resize"];
const VOLUME_HANDLE_PIXELS = 10;

export class PlanView {
  constructor(svg) {
    this.svg = svg;
    this.target = svg; // Where new elements go: the drawing itself, or one of its layer groups.
    this.scale = 80;
    this.offsetX = 0;
    this.offsetY = 0;
  }

  // Convert a world point (meters) to a screen point (pixels).
  toScreen(x, y) {
    return [x * this.scale + this.offsetX, -y * this.scale + this.offsetY];
  }

  // Convert a screen point (pixels) to a world point (meters).
  toWorld(screenX, screenY) {
    return [(screenX - this.offsetX) / this.scale, -(screenY - this.offsetY) / this.scale];
  }

  // Return where a mouse event happened, in screen pixels inside the SVG.
  eventToScreen(event) {
    const bounds = this.svg.getBoundingClientRect();

    return [event.clientX - bounds.left, event.clientY - bounds.top];
  }

  // Return where a mouse event happened, in world meters.
  eventToWorld(event) {
    return this.toWorld(...this.eventToScreen(event));
  }

  // Shift the view by a number of pixels.
  pan(deltaX, deltaY) {
    this.offsetX += deltaX;
    this.offsetY += deltaY;
  }

  // Zoom in or out while keeping the point under the mouse in place.
  zoomAt(screenX, screenY, factor) {
    const [worldX, worldY] = this.toWorld(screenX, screenY);
    this.scale = Math.min(Math.max(this.scale * factor, MIN_SCALE), MAX_SCALE);
    this.offsetX = screenX - worldX * this.scale;
    this.offsetY = screenY + worldY * this.scale;
  }

  // Zoom and center the view so the whole layout fits.
  fit(layout) {
    const points = layout.robot_start ? [...layout.nodes, layout.robot_start] : layout.nodes;
    const xs = points.map((point) => point.x);
    const ys = points.map((point) => point.y);
    const left = Math.min(...xs) - FIT_MARGIN;
    const right = Math.max(...xs) + FIT_MARGIN;
    const bottom = Math.min(...ys) - FIT_MARGIN;
    const top = Math.max(...ys) + FIT_MARGIN;

    const { width, height } = this.svg.getBoundingClientRect();
    this.scale = Math.min(width / (right - left), height / (top - bottom));
    this.offsetX = width / 2 - ((left + right) / 2) * this.scale;
    this.offsetY = height / 2 + ((bottom + top) / 2) * this.scale;
  }

  // Redraw everything. The selection is highlighted; the preview line shows a wall being drawn,
  // and the preview box a volume being dragged out (both in world meters, or null).
  // editingTask tells whether a task's layer is active, rather than the environment's.
  // Each layer's volumes are drawn as dashed boxes over its objects, with what they spawned see-through.
  render(layout, selection, previewLine, editingTask, previewBox = null) {
    this.svg.replaceChildren();
    this.editingTask = editingTask;
    const nodes = new Map(layout.nodes.map((node) => [node.id, node]));

    this.target = this.svg;
    this.drawGrid();
    const objects = layout.objects.toSorted((first, second) => first.pose.z - second.pose.z);
    const environmentObjects = objects.filter((item) => item.part !== "task");
    const taskObjects = objects.filter((item) => item.part === "task");

    // The environment layer.
    this.target = this.addLayer(false);
    environmentObjects.forEach((item) => this.drawObjectOutline(item, selection));
    layout.walls.forEach((wall) => this.drawWall(wall, nodes, selection));
    layout.openings.forEach((opening) => this.drawOpening(opening, layout.walls, nodes, selection));
    environmentObjects.forEach((item) => this.drawObjectDot(item, selection));
    const marked = markedNodes(layout.walls, selection);
    layout.nodes.forEach((node) => this.drawNode(node, thickestWallAt(layout.walls, node.id), marked.has(node.id)));
    this.drawVolumes(layout, "layout", selection);

    // The task layer on top.
    this.target = this.addLayer(true);
    taskObjects.forEach((item) => this.drawObjectOutline(item, selection));
    taskObjects.forEach((item) => this.drawObjectDot(item, selection));
    if (layout.robot_start) {
      this.drawRobotStart(layout.robot_start, selection);
    }
    this.drawVolumes(layout, "task", selection);

    // The selected item's tie line and turning handle go on top of both layers.
    this.target = this.svg;
    objects.forEach((item) => this.drawObjectTie(item, selection));
    layout.volumes.forEach((volume) => this.drawObjectTie(volume, selection));
    this.drawRotateHandle(layout, selection);

    if (previewLine) {
      this.drawPreviewLine(previewLine);
    }
    if (previewBox) {
      this.drawPreviewBox(previewBox);
    }
  }

  // Draw one layer's volumes, and the objects they spawned, which can't be clicked.
  drawVolumes(layout, part, selection) {
    layout.spawned.filter((item) => item.part === part).forEach((item) => this.drawSpawned(item));
    layout.volumes.filter((volume) => volume.part === part).forEach((volume) => this.drawVolume(volume, selection));
  }

  // Draw an object a volume spawned: a see-through outline, since it changes with the seed.
  drawSpawned(item) {
    const points = item.outline.map(([x, y]) => this.toScreen(x, y).join(","));
    const taskClass = item.part === "task" ? " task-object" : "";
    this.addElement("polygon", { points: points.join(" "), class: `spawned${taskClass}` });
  }

  // Draw a volume as a dashed box with its name in a corner.
  // Only its edge and its name can be clicked, so the objects inside it can still be picked.
  // A selected volume gets handles at its four corners for changing its size.
  drawVolume(volume, selection) {
    const points = volume.outline.map(([x, y]) => this.toScreen(x, y).join(",")).join(" ");
    const handle = { "data-kind": "volume", "data-id": volume.id };
    const selected = volume.id === selection ? " selected" : "";

    this.addElement("polygon", { points, class: `volume${selected}` });
    this.addElement("polygon", { points, class: "volume-edge", ...handle });

    const [x, y] = this.toScreen(...topLeftCorner(volume.outline));
    const label = this.addElement("text", { x: x + 4, y: y + 14, class: `volume-label${selected}`, ...handle });
    label.textContent = volume.id;

    if (volume.id === selection) {
      VOLUME_HANDLE_CORNERS.forEach((corner) => this.drawVolumeHandle(volume, corner));
    }
  }

  // Draw a white square with a blue outline on one corner of a selected volume, to drag it bigger or smaller.
  drawVolumeHandle(volume, corner) {
    const [x, y] = this.toScreen(...volume.outline[corner]);

    this.addElement("rect", {
      x: x - VOLUME_HANDLE_PIXELS / 2,
      y: y - VOLUME_HANDLE_PIXELS / 2,
      width: VOLUME_HANDLE_PIXELS,
      height: VOLUME_HANDLE_PIXELS,
      class: "opening-handle",
      style: `cursor: ${VOLUME_HANDLE_CURSORS[corner]}`,
      "data-kind": "volume-corner",
      "data-id": volume.id,
      "data-end": corner,
    });
  }

  // Draw the dashed box of a volume being dragged out, between two corners in world meters.
  drawPreviewBox([start, end]) {
    const [x1, y1] = this.toScreen(...start);
    const [x2, y2] = this.toScreen(...end);
    const box = { x: Math.min(x1, x2), y: Math.min(y1, y2), width: Math.abs(x2 - x1), height: Math.abs(y2 - y1) };

    this.addElement("rect", { ...box, class: "preview" });
  }

  // Draw grid lines every half meter, with stronger lines every meter.
  drawGrid() {
    const { width, height } = this.svg.getBoundingClientRect();
    const [left, top] = this.toWorld(0, 0);
    const [right, bottom] = this.toWorld(width, height);
    const step = this.scale < 30 ? 1 : 0.5;

    for (let x = Math.floor(left / step) * step; x <= right; x += step) {
      const [screenX] = this.toScreen(x, 0);
      const kind = isWholeMeter(x) ? "grid-major" : "grid-minor";
      this.addElement("line", { x1: screenX, y1: 0, x2: screenX, y2: height, class: kind });
    }

    for (let y = Math.floor(bottom / step) * step; y <= top; y += step) {
      const [, screenY] = this.toScreen(0, y);
      const kind = isWholeMeter(y) ? "grid-major" : "grid-minor";
      this.addElement("line", { x1: 0, y1: screenY, x2: width, y2: screenY, class: kind });
    }
  }

  // Draw a wall as a thick line between its two nodes.
  drawWall(wall, nodes, selection) {
    const [x1, y1] = this.toScreen(nodes.get(wall.start).x, nodes.get(wall.start).y);
    const [x2, y2] = this.toScreen(nodes.get(wall.end).x, nodes.get(wall.end).y);

    this.addElement("line", {
      x1, y1, x2, y2,
      "stroke-width": Math.max(wall.thickness * this.scale, MIN_WALL_PIXELS),
      class: classes("wall", wall.id === selection),
      "data-kind": "wall",
      "data-id": wall.id,
    });
  }

  // Draw a door or window as a colored stretch on top of its wall.
  drawOpening(opening, walls, nodes, selection) {
    const wall = walls.find((item) => item.id === opening.wall);
    const start = nodes.get(wall.start);
    const end = nodes.get(wall.end);

    // Find the opening's two ends along the wall.
    const length = Math.hypot(end.x - start.x, end.y - start.y);
    const directionX = (end.x - start.x) / length;
    const directionY = (end.y - start.y) / length;
    const near = opening.offset;
    const far = opening.offset + opening.width;
    const [x1, y1] = this.toScreen(start.x + directionX * near, start.y + directionY * near);
    const [x2, y2] = this.toScreen(start.x + directionX * far, start.y + directionY * far);

    const wallPixels = Math.max(wall.thickness * this.scale, MIN_WALL_PIXELS);
    this.addElement("line", {
      x1, y1, x2, y2,
      "stroke-width": wallPixels + 2,
      class: classes(`opening ${opening.type}`, opening.id === selection),
      "data-kind": "opening",
      "data-id": opening.id,
    });

    if (opening.leaf && opening.leaf !== "none") {
      this.drawLeaf(opening, start, [directionX, directionY], wall.thickness);
    }

    // A selected opening gets a handle at each end for changing its width.
    if (opening.id === selection) {
      const cursor = Math.abs(directionX) >= Math.abs(directionY) ? "ew-resize" : "ns-resize";
      this.drawOpeningHandle(opening.id, "near", x1, y1, wallPixels, cursor);
      this.drawOpeningHandle(opening.id, "far", x2, y2, wallPixels, cursor);
    }
  }

  // Draw a door's leaf the way floor plans do: standing open at a right angle from its hinge,
  // with a quarter circle showing the path of its free edge. Only a picture; it can't be clicked.
  drawLeaf(opening, start, [directionX, directionY], thickness) {
    const side = opening.swing === "left" ? 1 : -1;
    const [normalX, normalY] = [-directionY * side, directionX * side]; // Toward the side it opens to.
    // Facing the door from the side it opens to, a left-handed door has its hinges on the left (layout_file.py).
    const hingedAtStart = (opening.leaf === "left_handed") === (opening.swing === "right");
    const hingeAlong = hingedAtStart ? opening.offset : opening.offset + opening.width;
    const freeAlong = hingedAtStart ? opening.offset + opening.width : opening.offset;
    const face = thickness / 2;
    const at = (along, out) => [start.x + directionX * along + normalX * out, start.y + directionY * along + normalY * out];

    const [hingeX, hingeY] = at(hingeAlong, face);
    const [openX, openY] = at(hingeAlong, face + opening.width);
    const leaf = [this.toScreen(hingeX, hingeY), this.toScreen(openX, openY)];
    this.addElement("polyline", { points: leaf.map((point) => point.join(",")).join(" "), class: "door-leaf" });

    // The arc from the open leaf's end round to where the free edge rests when shut.
    const arc = [];
    for (let step = 0; step <= 16; step += 1) {
      const turn = (step / 16) * (Math.PI / 2);
      const along = hingeAlong + (freeAlong - hingeAlong) * Math.sin(turn);
      arc.push(this.toScreen(...at(along, face + opening.width * Math.cos(turn))));
    }
    this.addElement("polyline", { points: arc.map((point) => point.join(",")).join(" "), class: "door-swing" });
  }

  // Draw one end handle of a selected door or window.
  drawOpeningHandle(openingId, end, x, y, wallPixels, cursor) {
    const size = wallPixels + 4;

    this.addElement("rect", {
      x: x - size / 2,
      y: y - size / 2,
      width: size,
      height: size,
      class: "opening-handle",
      style: `cursor: ${cursor}`,
      "data-kind": "opening-end",
      "data-id": openingId,
      "data-end": end,
    });
  }

  // Draw an object's outline on the floor, as the server measured it from its prefab.
  // Task objects get their own color, so they stand out from the apartment's furniture.
  drawObjectOutline(item, selection) {
    const points = item.outline.map(([x, y]) => this.toScreen(x, y).join(","));

    this.addElement("polygon", {
      points: points.join(" "),
      class: objectClasses("object", item, selection),
      "data-kind": "object",
      "data-id": item.id,
    });
  }

  // Draw a dashed line from an object (or a volume) to what it's anchored to: a spot on a wall, or the object it rests on.
  // The line is shown for the selected object only, so the view stays calm.
  drawObjectTie(item, selection) {
    if (!item.tie || item.id !== selection) {
      return;
    }

    const [x1, y1] = this.toScreen(...(item.x === undefined ? middleOf(item.outline) : [item.x, item.y]));
    const [x2, y2] = this.toScreen(...item.tie);
    this.addElement("line", { x1, y1, x2, y2, class: "object-tie" });
  }

  // Draw a dot at an object's origin; small objects like eggs are grabbed by it.
  drawObjectDot(item, selection) {
    const [centerX, centerY] = this.toScreen(item.x, item.y);

    this.addElement("circle", {
      cx: centerX,
      cy: centerY,
      r: OBJECT_DOT_RADIUS,
      class: objectClasses("object-dot", item, selection),
      "data-kind": "object",
      "data-id": item.id,
    });
  }

  // Draw the robot's start spot as a circle with a line showing which way it faces.
  // The robot's start spot has the id "robot", so it can be selected like other items.
  drawRobotStart(start, selection) {
    const angle = (start.rotation * Math.PI) / 180;
    const [centerX, centerY] = this.toScreen(start.x, start.y);
    const [tipX, tipY] = this.toScreen(start.x + Math.cos(angle) * ROBOT_RADIUS, start.y + Math.sin(angle) * ROBOT_RADIUS);

    this.addElement("circle", {
      cx: centerX,
      cy: centerY,
      r: ROBOT_RADIUS * this.scale,
      class: classes("robot", selection === "robot"),
      "data-kind": "robot",
      "data-id": "robot",
    });
    this.addElement("line", { x1: centerX, y1: centerY, x2: tipX, y2: tipY, class: "robot-heading" });
  }

  // Draw a handle for turning the selected object or the robot's start spot:
  // a line pointing outward the way the item faces, ending in a circle to drag around.
  // It starts just past the item's edge and is drawn last, so it stays on top.
  // Objects against a wall always face away from it, so they get no handle.
  drawRotateHandle(layout, selection) {
    const isRobot = selection === "robot";
    const item = isRobot ? layout.robot_start : layout.objects.find((candidate) => candidate.id === selection);
    if (!item || item.anchor_kind === "wall") {
      return;
    }

    // Find where the line starts and ends, in screen pixels.
    const reach = isRobot ? ROBOT_RADIUS : Math.max(...item.outline.map(([x, y]) => Math.hypot(x - item.x, y - item.y)));
    const angle = (item.rotation * Math.PI) / 180;
    const [centerX, centerY] = this.toScreen(item.x, item.y);
    const inner = reach * this.scale + ROTATE_GAP;
    const outer = inner + ROTATE_LENGTH;
    const [directionX, directionY] = [Math.cos(angle), -Math.sin(angle)];

    const handle = { "data-kind": "rotate", "data-id": selection };
    this.addElement("line", {
      x1: centerX + directionX * inner,
      y1: centerY + directionY * inner,
      x2: centerX + directionX * outer,
      y2: centerY + directionY * outer,
      class: "rotate-line",
      ...handle,
    });
    this.addElement("circle", {
      cx: centerX + directionX * outer,
      cy: centerY + directionY * outer,
      r: ROTATE_RADIUS,
      class: "rotate-handle",
      ...handle,
    });
  }

  // Draw a node as a square as wide as the thickest wall it connects, like the corner posts in 3D.
  // A marked node is drawn as selected.
  drawNode(node, thickness, marked) {
    const [centerX, centerY] = this.toScreen(node.x, node.y);
    const size = Math.max(thickness * this.scale, MIN_WALL_PIXELS);

    this.addElement("rect", {
      x: centerX - size / 2,
      y: centerY - size / 2,
      width: size,
      height: size,
      class: classes("node", marked),
      "data-kind": "node",
      "data-id": node.id,
    });
  }

  // Draw a dashed line for the wall being drawn. The line is given in world meters.
  drawPreviewLine([start, end]) {
    const [x1, y1] = this.toScreen(...start);
    const [x2, y2] = this.toScreen(...end);

    this.addElement("line", { x1, y1, x2, y2, class: "preview" });
  }

  // Add a group for the environment's or the task's layer; it's faded and locked when it's not being edited.
  // Fading the group as a whole keeps overlapping parts, like wall ends under a corner node, from looking darker.
  addLayer(inTask) {
    const group = document.createElementNS(SVG_NS, "g");
    if (inTask !== this.editingTask) {
      group.setAttribute("class", "faded locked");
    }
    this.svg.appendChild(group);

    return group;
  }

  // Create an SVG element with the given attributes and add it to the drawing.
  addElement(tag, attributes) {
    const element = document.createElementNS(SVG_NS, tag);
    for (const [name, value] of Object.entries(attributes)) {
      element.setAttribute(name, value);
    }
    this.target.appendChild(element);

    return element;

    return element;
  }
}

// Return the thickness of the thickest wall connected to a node, in meters.
function thickestWallAt(walls, nodeId) {
  const thicknesses = walls.filter((wall) => wall.start === nodeId || wall.end === nodeId).map((wall) => wall.thickness);

  return Math.max(0, ...thicknesses);
}

// Return the ids of the nodes to show as selected: the selected node, or both ends of the selected wall.
function markedNodes(walls, selection) {
  const wall = walls.find((candidate) => candidate.id === selection);

  return new Set(wall ? [wall.start, wall.end] : [selection]);
}

// Build a class list, adding "selected" when the item is selected.
function classes(base, selected) {
  return selected ? `${base} selected` : base;
}

// Build an object's class list: task objects are marked, and so is the selected one.
function objectClasses(base, item, selection) {
  return classes(item.part === "task" ? `${base} task-object` : base, item.id === selection);
}

// Tell whether a grid line sits on a whole meter.
function isWholeMeter(value) {
  return Math.abs(value - Math.round(value)) < 1e-6;
}

// Return the corner of an outline that's top-left on the screen: the smallest x, then the largest y.
function topLeftCorner(outline) {
  return outline.reduce((best, corner) => (corner[0] - corner[1] < best[0] - best[1] ? corner : best));
}

// Return the middle of an outline's corners.
function middleOf(outline) {
  const sum = outline.reduce(([x, y], corner) => [x + corner[0], y + corner[1]], [0, 0]);

  return [sum[0] / outline.length, sum[1] / outline.length];
}
