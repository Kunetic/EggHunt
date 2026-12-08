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
class WorldState:
    """Everything the controllers know at one moment."""

    time: float  # Seconds since the start.
    robot: RobotState
    objects: list[ObjectState]
    floor_map: FloorMap | None = None  # Where the robot can drive; None when no map is known.

    def find(self, object_id: str) -> ObjectState:
        """Return the object with this id, or raise when it isn't known."""

        for item in self.objects:
            if item.id == object_id:
                return item

        raise ValueError(f"Unknown object {object_id}")
