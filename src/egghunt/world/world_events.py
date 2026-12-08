"""Notices moments that matter in the world, like the robot picking something up or dropping it.

Controllers could check the world state every tick for such changes themselves.
Instead, an EventDetector compares each new world state with what it saw before,
and reports what changed as named events. A state machine can then react to an event
in whichever state it happens.
"""

from egghunt.world.world_state import WorldState

GRASPED = "grasped"  # Something new is held between the fingertips.
DROPPED = "dropped"  # The held object has left the fingertips.

# Seconds the held object must stay out of the fingertips to count as dropped.
# A firm grip can lose touch for a moment while the robot moves; that isn't a drop.
DROP_SECONDS = 0.2


class EventDetector:
    """Turns a stream of world states into grasp and drop events."""

    def __init__(self) -> None:
        self.held = None  # The object the robot holds, as far as the events so far tell.
        self.last_held_time = 0.0  # World time when the held object was last between the fingertips.

    def detect(self, world: WorldState) -> list[str]:
        """Return the events that happened since the last world state."""

        holding = world.robot.holding

        # Something between the fingertips is held; it's a grasp when it wasn't held before.
        if holding is not None:
            events = [GRASPED] if holding != self.held else []
            self.held = holding
            self.last_held_time = world.time

            return events

        # A held object that has been out of the fingertips long enough is dropped.
        if self.held is not None and world.time - self.last_held_time >= DROP_SECONDS:
            self.held = None

            return [DROPPED]

        return []
