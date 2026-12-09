"""Presses a door's lever down with the hand gripping its bar, the hand and wrist following the bar as it turns.

The press itself is PressLever's: the lift's target never runs far below the lift, so the force on the lever stays
small. Unlike PressLever, it doesn't ease off the moment the latch lets go: the latch lets go just short of where it
catches again, and eased off, the lever springs back up that little and the latch holds the door shut against the
pull that follows. So it presses on, at PressLever's force, until the lever has turned well past that.
The grip spot swings round the lever's spindle as the lever turns, toward the spindle as it goes down, so the hand is
steered along with it (see door_pull.on_turned_lever), and the wrist rolls with the bar: the fingers then keep their
place on the bar instead of being dragged along it.
"""

from egghunt.robot.door_pull import lever_turn, on_turned_lever, steer_hand
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.state_machine import State
from egghunt.robot.states.press_lever import PRESS_LEAD, PressLever
from egghunt.robot.states.targets import PointFn
from egghunt.world.world_state import WorldState


class PressHeldLever:
    """Presses the held lever down until the latch lets go, the hand on the grip spot and the wrist rolled with it."""

    def __init__(self, press: PressLever, grip: PointFn, rest_roll: float, turn: float) -> None:
        """press lowers the lift; grip gives the grip spot with the lever at rest; rest_roll is the wrist's roll
        holding the lever at rest, and the wrist rolls the same way the lever turns; turn is how far, in radians, the
        lever is pressed down at least, once the latch has let go."""

        self.press = press
        self.turn = turn
        self.grip = on_turned_lever(grip)
        self.rest_roll = rest_roll
        self.last_time = 0.0

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Note the lift's height with the lever at rest."""

        memory.lever_grip_lift = world.robot.lift
        self.last_time = world.time
        self.press.enter(memory, world)

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Press and follow the bar; report "unlatched" once the latch has let go and the lever is turned down far
        enough, or "missed" as PressLever does."""

        seconds = world.time - self.last_time
        self.last_time = world.time
        x, y, _ = self.grip(memory, world)
        steer_hand(memory, world, (x, y), seconds)
        turned = lever_turn(memory, world)
        memory.targets["wrist_roll"] = self.rest_roll + turned

        outcome = self.press.update(memory, world)
        if outcome == "unlatched":
            # Keep pressing as hard as before; the lift's target stays put while the lever goes on down.
            memory.targets["lift"] = min(memory.targets["lift"], world.robot.lift - PRESS_LEAD)
            if turned < self.turn:
                return None

        return outcome


class RollWithLever:
    """Keeps the wrist rolled with the held lever, as far as it's turned; for running alongside another state."""

    def __init__(self, rest_roll: float) -> None:
        """rest_roll is the wrist's roll holding the lever at rest."""

        self.rest_roll = rest_roll

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Set the roll; report "done" at once, so it never holds up the state alongside."""

        memory.targets["wrist_roll"] = self.rest_roll + lever_turn(memory, world)

        return "done"


class KeepLeverDown:
    """Runs a state while the hand keeps holding the lever down gently, the wrist rolled with it: the lift's target is
    set a little below the lift at the start, and stays there, so the lever can't spring up, nor the hand drop far if
    it loses the bar."""

    def __init__(self, state: State, rest_roll: float, lead: float) -> None:
        """state is the state to run meanwhile; rest_roll is the wrist's roll holding the lever at rest; lead is how
        many meters below the lift its target is set."""

        self.state = state
        self.rest_roll = rest_roll
        self.lead = lead

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        memory.targets["lift"] = world.robot.lift - self.lead
        self.state.enter(memory, world)

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Run the state, then roll the wrist with the lever; report what the state reports."""

        outcome = self.state.update(memory, world)
        memory.targets["wrist_roll"] = self.rest_roll + lever_turn(memory, world)

        return outcome
