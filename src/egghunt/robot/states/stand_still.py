"""Tells when a joint has finished a move: it's close to its target and has stopped moving.

"Close" leaves room for the lift, which settles a little below its target under its own weight.
Waiting for it to stop as well makes sure it has settled.
"""

STILL_DISTANCE = 0.0002  # Meters a joint may move per tick and still count as standing still.
STILL_TICKS = 10  # Ticks a joint must stand still before its move counts as finished.
CLOSE_ENOUGH = 0.03  # Meters from the target that count as close.


class StillWatcher:
    """Watches one joint value over the ticks."""

    def __init__(self) -> None:
        self.last_value = None
        self.still_ticks = 0

    def has_arrived(self, value: float, target: float) -> bool:
        """Record this tick's value; tell whether the joint is close to its target and has stood still long enough."""

        moving = self.last_value is None or abs(value - self.last_value) > STILL_DISTANCE
        moving = moving or abs(value - target) > CLOSE_ENOUGH
        self.still_ticks = 0 if moving else self.still_ticks + 1
        self.last_value = value

        return self.still_ticks >= STILL_TICKS
