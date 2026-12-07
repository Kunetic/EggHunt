"""A map of where on the floor the robot can drive, as a grid of free and blocked cells.

For now the map is read straight from the simulation: every fixed shape that could
touch the robot blocks the cells under it. Later the same map can be built from the
robot's lidar. Blocked cells are grown by the robot's radius, so a path planner can
treat the robot as a single point.
"""

from dataclasses import dataclass

import mujoco
import numpy as np

CELL_SIZE = 0.05  # Meters per grid cell.
LOWEST_OBSTACLE = 0.02  # Meters; anything lower (like the floor) doesn't block.
ROBOT_HEIGHT = 1.5  # Meters; anything higher doesn't block.
BORDER = 0.5  # Meters of map around the outermost obstacles.


@dataclass(frozen=True)
class FloorMap:
    """A grid over the floor. Row 0 is at the lowest y, column 0 at the lowest x."""

    origin: tuple[float, float]  # World x, y of the corner of cell (0, 0).
    cell_size: float
    blocked: np.ndarray  # True where the robot's center may not go.

    def cell_at(self, x: float, y: float) -> tuple[int, int]:
        """Return the row and column of the cell holding a world point."""

        return int((y - self.origin[1]) // self.cell_size), int((x - self.origin[0]) // self.cell_size)

    def center_of(self, row: int, column: int) -> tuple[float, float]:
        """Return the world x, y of a cell's center."""

        return self.origin[0] + (column + 0.5) * self.cell_size, self.origin[1] + (row + 0.5) * self.cell_size

    def is_free(self, row: int, column: int) -> bool:
        """Tell whether a cell is on the map and not blocked."""

        rows, columns = self.blocked.shape
        return 0 <= row < rows and 0 <= column < columns and not self.blocked[row, column]


def build_floor_map(model: mujoco.MjModel, data: mujoco.MjData, robot_radius: float) -> FloorMap:
    """Build the map from the fixed shapes in the simulation, grown by the robot's radius."""

    obstacles = [geom for geom in range(model.ngeom) if is_obstacle(model, data, geom)]
    corners = np.array([corner for geom in obstacles for corner in footprint_corners(model, data, geom)])
    low, high = corners.min(axis=0) - BORDER, corners.max(axis=0) + BORDER

    # One cell center per grid cell, then mark the cells under each obstacle.
    columns, rows = np.ceil((high - low) / CELL_SIZE).astype(int)
    xs = low[0] + (np.arange(columns) + 0.5) * CELL_SIZE
    ys = low[1] + (np.arange(rows) + 0.5) * CELL_SIZE
    grid_x, grid_y = np.meshgrid(xs, ys)
    blocked = np.zeros((rows, columns), dtype=bool)
    for geom in obstacles:
        blocked |= covers(model, data, geom, grid_x, grid_y)

    return FloorMap((float(low[0]), float(low[1])), CELL_SIZE, grow(blocked, robot_radius / CELL_SIZE))


def is_obstacle(model: mujoco.MjModel, data: mujoco.MjData, geom: int) -> bool:
    """Tell whether a shape is fixed in place, can collide, isn't the floor, and is at the robot's height."""

    fixed = model.body_weldid[model.geom_bodyid[geom]] == 0
    collides = model.geom_contype[geom] or model.geom_conaffinity[geom]
    is_plane = model.geom_type[geom] == mujoco.mjtGeom.mjGEOM_PLANE
    center_z = data.geom_xpos[geom][2]
    reach_z = model.geom_rbound[geom]

    at_robot_height = center_z + reach_z > LOWEST_OBSTACLE and center_z - reach_z < ROBOT_HEIGHT

    return bool(fixed and collides and not is_plane and at_robot_height)


def footprint_corners(model: mujoco.MjModel, data: mujoco.MjData, geom: int) -> list[np.ndarray]:
    """Return the level x, y corners of a shape's bounding box."""

    center, half = model.geom_aabb[geom][:3], model.geom_aabb[geom][3:]
    rotation = data.geom_xmat[geom].reshape(3, 3)
    signs = [(sx, sy) for sx in (-1, 1) for sy in (-1, 1)]

    return [(data.geom_xpos[geom] + rotation @ (center + half * [sx, sy, 0]))[:2] for sx, sy in signs]


def covers(model: mujoco.MjModel, data: mujoco.MjData, geom: int, grid_x: np.ndarray, grid_y: np.ndarray) -> np.ndarray:
    """Return which cell centers lie under a shape's bounding box, seen from above.

    Shapes are assumed to be turned only around the vertical axis, like walls and furniture.
    """

    rotation = data.geom_xmat[geom].reshape(3, 3)
    center = data.geom_xpos[geom] + rotation @ model.geom_aabb[geom][:3]
    half = model.geom_aabb[geom][3:]

    # Express each cell center along the shape's own level axes.
    delta_x, delta_y = grid_x - center[0], grid_y - center[1]
    along_x = delta_x * rotation[0, 0] + delta_y * rotation[1, 0]
    along_y = delta_x * rotation[0, 1] + delta_y * rotation[1, 1]

    return (np.abs(along_x) <= half[0]) & (np.abs(along_y) <= half[1])


def grow(blocked: np.ndarray, radius_cells: float) -> np.ndarray:
    """Block every cell within a radius (in cells) of a blocked cell."""

    grown = blocked.copy()
    reach = int(np.ceil(radius_cells))
    rows, columns = blocked.shape
    for row_shift in range(-reach, reach + 1):
        for column_shift in range(-reach, reach + 1):
            if row_shift**2 + column_shift**2 > radius_cells**2:
                continue
            # Shift the blocked cells by this offset and add them in.
            from_rows = slice(max(0, -row_shift), rows - max(0, row_shift))
            from_columns = slice(max(0, -column_shift), columns - max(0, column_shift))
            to_rows = slice(max(0, row_shift), rows - max(0, -row_shift))
            to_columns = slice(max(0, column_shift), columns - max(0, -column_shift))
            grown[to_rows, to_columns] |= blocked[from_rows, from_columns]

    return grown
