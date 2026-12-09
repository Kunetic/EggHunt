"""Hooks the hand round a door's free edge, in behind the leaf.

The fingers have been brought straight past the edge to behind the leaf. Now the wrist curls them in toward the
hinge while the wheels and the arm bring the grasp point to the hook spot (see door_pull), following the leaf as the
curling hand drags it a little further open.
"""

from egghunt.robot.door_pull import curl_yaw, hook_spot, steer_hand, turn_wrist_toward
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

THERE = 0.012  # Meters off the hook spot, ahead or sideways, that count as there.
YAW_THERE = 0.02  # Radians off the curled wrist yaw that count as there.
STEADY = 0.4  # Seconds the hand must be there before it counts as hooked.
# Seconds the hook may take. The fingertips may well come up against the back face just short of the spot, which
# is as good: they're behind the leaf.
TOO_LONG = 12.0


class HookLeafEdge:
    """Curls the hand in behind the leaf of the memory's door."""

    def __init__(self) -> None:
        self.started = 0.0
        self.last_time = 0.0
        self.there_since: float | None = None

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        self.started = world.time
        self.last_time = world.time
        self.there_since = None

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Steer the hand and curl the wrist; report "done" once the hand is hooked, or has tried long enough."""

        seconds = world.time - self.last_time
        self.last_time = world.time
        door = world.find_door(memory.door_id)
        ahead, sideways = steer_hand(memory, world, hook_spot(door), seconds)
        goal = curl_yaw(door, world.robot.yaw)
        turn_wrist_toward(memory, goal, seconds)

        there = abs(ahead) < THERE and abs(sideways) < THERE and abs(memory.targets["wrist_yaw"] - goal) < YAW_THERE
        if not there:
            self.there_since = None
        elif self.there_since is None:
            self.there_since = world.time
        if self.there_since is not None and world.time - self.there_since > STEADY:
            return "done"
        return "done" if world.time - self.started > TOO_LONG else None
