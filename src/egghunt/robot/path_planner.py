"""Finds a way across the floor map from one spot to another, around walls and furniture.

It searches the grid with A* (moving to any of the eight neighboring cells),
then cuts corners wherever a straight line stays on free cells, leaving
a few straight stretches for the robot to drive.
"""

import heapq
import math

from egghunt.world.floor_map import FloorMap

NEIGHBORS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def plan_path(
    floor_map: FloorMap, start: tuple[float, float], goal: tuple[float, float]
) -> list[tuple[float, float]] | None:
    """Return waypoints from start to goal, ending exactly at the goal, or None when there is no way.

    The start may lie in a blocked cell (the robot may stand close to something); the search leaves it.
    """

    start_cell, goal_cell = floor_map.cell_at(*start), floor_map.cell_at(*goal)
    if not floor_map.is_free(*goal_cell):
        return None

    cells = search(floor_map, start_cell, goal_cell)
    if cells is None:
        return None

    points = [start, *(floor_map.center_of(*cell) for cell in cells[1:-1]), goal]

    return shorten(floor_map, points)[1:]


def search(floor_map: FloorMap, start: tuple[int, int], goal: tuple[int, int]) -> list[tuple[int, int]] | None:
    """Return the cells of the shortest grid path from start to goal, with A*, or None."""

    came_from = {start: start}
    cost = {start: 0.0}
    queue = [(distance(start, goal), start)]

    while queue:
        _, cell = heapq.heappop(queue)
        if cell == goal:
            return trace_back(came_from, goal)

        for row_step, column_step in NEIGHBORS:
            neighbor = (cell[0] + row_step, cell[1] + column_step)
            new_cost = cost[cell] + math.hypot(row_step, column_step)
            if floor_map.is_free(*neighbor) and new_cost < cost.get(neighbor, math.inf):
                cost[neighbor] = new_cost
                came_from[neighbor] = cell
                heapq.heappush(queue, (new_cost + distance(neighbor, goal), neighbor))

    return None


def trace_back(came_from: dict, goal: tuple[int, int]) -> list[tuple[int, int]]:
    """Follow the search's links back from the goal to the start, and return the cells in driving order."""

    cells = [goal]
    while came_from[cells[-1]] != cells[-1]:
        cells.append(came_from[cells[-1]])

    return cells[::-1]


def shorten(floor_map: FloorMap, points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Drop every point that the robot can skip by driving straight to a later one."""

    kept = [points[0]]
    index = 0
    while index < len(points) - 1:
        # Jump to the farthest point still in a straight, free line.
        farthest = index + 1
        for later in range(len(points) - 1, index + 1, -1):
            if is_clear(floor_map, points[index], points[later]):
                farthest = later
                break
        kept.append(points[farthest])
        index = farthest

    return kept


def is_clear(floor_map: FloorMap, start: tuple[float, float], end: tuple[float, float]) -> bool:
    """Tell whether a straight line stays on free cells, checking every half cell along it.

    The line's first cell is allowed to be blocked, like the start in plan_path.
    """

    steps = max(1, int(math.dist(start, end) / (floor_map.cell_size / 2)))
    for step in range(1, steps + 1):
        x = start[0] + (end[0] - start[0]) * step / steps
        y = start[1] + (end[1] - start[1]) * step / steps
        cell = floor_map.cell_at(x, y)
        if cell != floor_map.cell_at(*start) and not floor_map.is_free(*cell):
            return False

    return True


def distance(cell: tuple[int, int], other: tuple[int, int]) -> float:
    """Straight-line distance between two cells, in cells."""

    return math.dist(cell, other)
