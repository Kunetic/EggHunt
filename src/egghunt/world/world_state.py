"""The world as the robot's controllers know it.

Controllers read only a WorldState, never the simulator. For now the state is read
straight from the simulation (see sim_reader.py), so positions are exact.
Later the same state can be filled from the robot's sensors instead,
and the controllers won't need to change.
"""

import math
from dataclasses import dataclass

from egghunt.world.floor_map import FloorMap


@dataclass(frozen=True)
class RobotState:
    """Where the robot is and how its joints stand. Distances in meters, angles in radians."""

    x: float
    y: float
    yaw: float  # Which way the robot faces; 0 is along the world's x-axis.
    lift: float  # Height of the lift on the mast.
    arm: float  # How far the telescopic arm is extended.
    gripper: float  # How far the gripper is open.
    grasp_point: tuple[float, float, float]  # The spot between the gripper's fingertips.
    holding: str | None = None  # The id of the object between the fingertips, or None when the hand is empty.
    basket_floor: tuple[float, float, float] = (0.0, 0.0, 0.0)  # Middle of the underside of the robot basket's floor.
    wrist_yaw: float = 0.0  # How far the wrist is turned about its yaw axis; 0 with the fingers along the arm.


@dataclass(frozen=True)
class ObjectState:
    """A thing the robot's task is about, such as an egg."""

    id: str
    kind: str
    position: tuple[float, float, float]
    # The level unit direction of its long axis, like an egg's lying on its side; (1, 0) for a thing without one.
    long_axis: tuple[float, float] = (1.0, 0.0)


@dataclass(frozen=True)
class DoorState:
    """A door with a leaf. Points are on the floor plan, in meters; the lever points also have a height.

    The doorway runs from the hinge to where the leaf's free edge is when shut, on the face of the wall
    the door opens to. The leaf swings toward opens_to, so it's pushed open from the other side.
    """

    id: str
    hinge: tuple[float, float]
    free_edge: tuple[float, float]  # Where the leaf's free edge is when the door is shut.
    opens_to: tuple[float, float]  # Level unit direction the leaf swings to.
    angle: float  # Radians the leaf is open; 0 when shut.
    latched: bool
    # A spot near the end of the lever on each face, to press down, where it is with the lever at rest.
    levers: tuple[tuple[float, float, float], ...]

    @property
    def middle(self) -> tuple[float, float]:
        """The middle of the doorway."""

        return (self.hinge[0] + self.free_edge[0]) / 2, (self.hinge[1] + self.free_edge[1]) / 2

    def depth_of(self, x: float, y: float) -> float:
        """How far a point is from the doorway toward the side the door opens to; negative on the push side."""

        return (x - self.hinge[0]) * self.opens_to[0] + (y - self.hinge[1]) * self.opens_to[1]

    def lever_on_push_side(self) -> tuple[float, float, float]:
        """The lever spot on the face the door is pushed open from."""

        return min(self.levers, key=lambda lever: self.depth_of(lever[0], lever[1]))

    def lever_on_pull_side(self) -> tuple[float, float, float]:
        """The lever spot on the face the door is pulled open from."""

        return max(self.levers, key=lambda lever: self.depth_of(lever[0], lever[1]))

    def leaf_directions(self, angle: float) -> tuple[tuple[float, float], tuple[float, float]]:
        """With the leaf open by an angle: the level direction along it, from the hinge toward its free edge, and the
        one straight out of the face it's pulled from."""

        width = math.dist(self.hinge, self.free_edge)
        shut_x, shut_y = (self.free_edge[0] - self.hinge[0]) / width, (self.free_edge[1] - self.hinge[1]) / width
        out_x, out_y = self.opens_to
        cos, sin = math.cos(angle), math.sin(angle)

        return (shut_x * cos + out_x * sin, shut_y * cos + out_y * sin), (
            out_x * cos - shut_x * sin,
            out_y * cos - shut_y * sin,
        )

    def leaf_point(self, from_edge: float, out: float, angle: float | None = None) -> tuple[float, float]:
        """A spot from_edge in from the leaf's free edge, and out in front of the face it's pulled from (behind the
        leaf when negative), with the leaf where it is now, or open by an angle."""

        along, normal = self.leaf_directions(self.angle if angle is None else angle)
        distance = math.dist(self.hinge, self.free_edge) - from_edge

        return (
            self.hinge[0] + along[0] * distance + normal[0] * out,
            self.hinge[1] + along[1] * distance + normal[1] * out,
        )

    def leaf_coords(self, x: float, y: float) -> tuple[float, float]:
        """How far a level point lies along the leaf from its hinge, and how far out in front of the face it's pulled
        from (negative behind it), with the leaf where it is now."""

        along, normal = self.leaf_directions(self.angle)
        dx, dy = x - self.hinge[0], y - self.hinge[1]

        return dx * along[0] + dy * along[1], dx * normal[0] + dy * normal[1]


@dataclass(frozen=True)
class DrawerState:
    """A drawer that slides out of a piece of furniture. Points are in meters; level directions are unit vectors."""

    id: str
    handle: tuple[float, float, float]  # The middle of the handle's bar, where it is now.
    pull: tuple[float, float]  # The level direction the drawer slides out in.
    opening: float  # Meters the drawer is out; 0 when shut.
    max_opening: float  # Meters it can slide out.
    front: tuple[float, float]  # The middle of the drawer front's outer face, where it is now.
    top: float  # The height of the top edge of the drawer's front.
    half_width: float = 0.2  # Half the width of the drawer's front, across the way it slides.

    def shut(self, point: tuple[float, float, float]) -> tuple[float, float, float]:
        """Where a point on the drawer is when the drawer is shut."""

        x, y, z = point
        return x - self.pull[0] * self.opening, y - self.pull[1] * self.opening, z

    def out_of_furniture(self, x: float, y: float) -> float:
        """How far a point lies out in front of the furniture's face, the drawer front's place when shut."""

        face_x, face_y, _ = self.shut((*self.front, 0.0))
        return (x - face_x) * self.pull[0] + (y - face_y) * self.pull[1]


@dataclass(frozen=True)
class WorldState:
    """Everything the controllers know at one moment."""

    time: float  # Seconds since the start.
    robot: RobotState
    objects: list[ObjectState]
    floor_map: FloorMap | None = None  # Where the robot can drive; None when no map is known.
    doors: tuple[DoorState, ...] = ()  # The doors with a leaf, which the robot may have to open.
    drawers: tuple[DrawerState, ...] = ()  # The drawers with a handle, which the robot may have to open.

    def find(self, object_id: str) -> ObjectState:
        """Return the object with this id, or raise when it isn't known."""

        for item in self.objects:
            if item.id == object_id:
                return item

        raise ValueError(f"Unknown object {object_id}")

    def find_door(self, door_id: str) -> DoorState:
        """Return the door with this id, or raise when it isn't known."""

        for door in self.doors:
            if door.id == door_id:
                return door

        raise ValueError(f"Unknown door {door_id}")

    def find_drawer(self, drawer_id: str) -> DrawerState:
        """Return the drawer with this id, or raise when it isn't known."""

        for drawer in self.drawers:
            if drawer.id == drawer_id:
                return drawer

        raise ValueError(f"Unknown drawer {drawer_id}")
