"""The world as the robot's controllers know it.

Controllers read only a WorldState, never the simulator. For now the state is read
straight from the simulation (see sim_reader.py), so positions are exact.
Later the same state can be filled from the robot's sensors instead,
and the controllers won't need to change.
"""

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


@dataclass(frozen=True)
class ObjectState:
    """A thing the robot's task is about, such as an egg."""

    id: str
    kind: str
    position: tuple[float, float, float]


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


@dataclass(frozen=True)
class WorldState:
    """Everything the controllers know at one moment."""

    time: float  # Seconds since the start.
    robot: RobotState
    objects: list[ObjectState]
    floor_map: FloorMap | None = None  # Where the robot can drive; None when no map is known.
    doors: tuple[DoorState, ...] = ()  # The doors with a leaf, which the robot may have to open.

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
