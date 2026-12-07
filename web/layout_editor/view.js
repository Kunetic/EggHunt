// Draws a layout in top view as SVG, and handles panning and zooming.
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

export class PlanView {
  constructor(svg) {
    this.svg = svg;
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

  // Redraw everything. The selection is highlighted; the preview line shows a wall being drawn.
  render(layout, selection, previewLine) {
    this.svg.replaceChildren();
    const nodes = new Map(layout.nodes.map((node) => [node.id, node]));

    this.drawGrid();
    layout.furniture.forEach((piece) => this.drawFurniture(piece, selection));
    layout.walls.forEach((wall) => this.drawWall(wall, nodes, selection));
    layout.openings.forEach((opening) => this.drawOpening(opening, layout.walls, nodes, selection));
    if (layout.robot_start) {
      this.drawRobotStart(layout.robot_start, selection);
    }
    const marked = markedNodes(layout.walls, selection);
    layout.nodes.forEach((node) => this.drawNode(node, thickestWallAt(layout.walls, node.id), marked.has(node.id)));
    this.drawRotateHandle(layout, selection);

    if (previewLine) {
      this.drawPreviewLine(previewLine);
    }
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

    // A selected opening gets a handle at each end for changing its width.
    if (opening.id === selection) {
      const cursor = Math.abs(directionX) >= Math.abs(directionY) ? "ew-resize" : "ns-resize";
      this.drawOpeningHandle(opening.id, "near", x1, y1, wallPixels, cursor);
      this.drawOpeningHandle(opening.id, "far", x2, y2, wallPixels, cursor);
    }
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

  // Draw a piece of furniture as a turned rectangle.
  drawFurniture(piece, selection) {
    const [width, depth] = piece.size;
    const angle = (piece.rotation * Math.PI) / 180;
    const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([signX, signY]) => {
      const localX = (signX * width) / 2;
      const localY = (signY * depth) / 2;
      const x = piece.x + localX * Math.cos(angle) - localY * Math.sin(angle);
      const y = piece.y + localX * Math.sin(angle) + localY * Math.cos(angle);

      return this.toScreen(x, y).join(",");
    });

    this.addElement("polygon", {
      points: corners.join(" "),
      class: classes("furniture", piece.id === selection),
      "data-kind": "furniture",
      "data-id": piece.id,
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

  // Draw a handle for turning the selected piece of furniture or the robot's start spot:
  // a line pointing outward the way the item faces, ending in a circle to drag around.
  // It starts just past the item's edge and is drawn last, so it stays on top.
  drawRotateHandle(layout, selection) {
    const isRobot = selection === "robot";
    const item = isRobot ? layout.robot_start : layout.furniture.find((piece) => piece.id === selection);
    if (!item) {
      return;
    }

    // Find where the line starts and ends, in screen pixels.
    const reach = isRobot ? ROBOT_RADIUS : item.size[0] / 2;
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

  // Create an SVG element with the given attributes and add it to the drawing.
  addElement(tag, attributes) {
    const element = document.createElementNS(SVG_NS, tag);
    for (const [name, value] of Object.entries(attributes)) {
      element.setAttribute(name, value);
    }
    this.svg.appendChild(element);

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

// Tell whether a grid line sits on a whole meter.
function isWholeMeter(value) {
  return Math.abs(value - Math.round(value)) < 1e-6;
}
