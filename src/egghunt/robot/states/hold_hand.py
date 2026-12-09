"""Holds the hand where it is with the wheels and the arm, while another state moves the lift or the wrist.

Used to let a pulled door's lever back up under control: the hand keeps its place, so the leaf, held by the lever,
doesn't swing as the lever turns. Standing sideways to the door, it's the arm that holds the leaf, and the arm's servo
is soft: it gives way to the leaf's steady push on the hand as the lever rises. Held firmly, the arm's target also
gathers the hand's sideways error over time, and pushes back harder. Held on the lever's turning bar, the hand moves
along the bar with the grip spot as the lever comes up, round the lever's spindle (see door_pull.on_turned_lever).
"""

import math

from egghunt.robot.door_pull import LEVER_GRIP_RADIUS, lever_turn, steer_hand
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.state_machine import State
from egghunt.robot.stretch_geometry import ARM_MAX
from egghunt.world.world_state import WorldState

HOLD_GAIN = 4.0  # Per second; how fast the arm's target gathers the hand's sideways error.


class HoldHand:
    """Runs a state, and keeps the grasp point where it was when the state started."""

    def __init__(self, state: State, firmly: bool = False, on_turning_lever: bool = False) -> None:
        """state is the state to run meanwhile; firmly makes the arm gather the hand's sideways error;
        on_turning_lever moves the held spot along the memory's door's lever bar as the lever turns."""

        self.state = state
        self.firmly = firmly
        self.on_turning_lever = on_turning_lever
        self.start_inward = 0.0
        self.spot = (0.0, 0.0)
        self.last_time = 0.0
        self.gathered = 0.0

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        self.spot = world.robot.grasp_point[:2]
        self.start_inward = self.inward(memory, world)
        self.last_time = world.time
        self.gathered = 0.0
        self.state.enter(memory, world)

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Run the state, then hold the hand; report what the state reports."""

        seconds = world.time - self.last_time
        self.last_time = world.time
        outcome = self.state.update(memory, world)
        spot = self.spot
        if self.on_turning_lever:
            door = world.find_door(memory.door_id)
            (along_x, along_y), _ = door.leaf_directions(door.angle)
            moved = self.inward(memory, world) - self.start_inward
            spot = (spot[0] + along_x * moved, spot[1] + along_y * moved)
        _, sideways = steer_hand(memory, world, spot, seconds)
        if self.firmly:
            self.gathered += HOLD_GAIN * sideways * seconds
            memory.targets["arm"] = min(max(world.robot.arm + sideways + self.gathered, 0.0), ARM_MAX)

        return outcome

    def inward(self, memory: HuntMemory, world: WorldState) -> float:
        """How far, in meters, the grip spot has swung toward the lever's spindle, with the lever turned as now."""

        return LEVER_GRIP_RADIUS * (1 - math.cos(lever_turn(memory, world))) if self.on_turning_lever else 0.0
