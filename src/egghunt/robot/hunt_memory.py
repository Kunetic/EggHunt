"""What the egg hunt's states share while the hunt runs.

States read and change this memory: which egg is being fetched, which way to reach,
and the targets for the robot's actuators. The state machine turns the targets
into commands for the robot after every state update.
"""

from dataclasses import dataclass, field

from egghunt.robot.base_driver import ramp_wheels
from egghunt.robot.stretch_geometry import STARTING_TARGETS


@dataclass
class HuntMemory:
    """The shared memory of the egg hunt."""

    eggs_left: list[str]  # Ids of the eggs still to fetch; without a floor map, they're fetched in this order.
    approaches: dict[str, tuple[float, float]]  # For each egg, the level direction to reach toward it.
    drawers: dict[str, str] = field(default_factory=dict)  # For each egg in a drawer, the drawer's id.
    on_floor: set[str] = field(default_factory=set)  # The eggs lying on the floor, reached from any side.
    egg_id: str | None = None  # The egg being fetched.
    approach: tuple[float, float] = (1.0, 0.0)  # The level direction the arm reaches in, for the current target.
    failed_attempts: dict[str, int] = field(default_factory=dict)  # For each egg, how many tries to fetch it failed.
    door_id: str | None = None  # The door being opened on the way, if any.
    approach_before_door: tuple[float, float] = (1.0, 0.0)  # The reach direction to go back to after the door.
    drawer_id: str | None = None  # The drawer the egg being fetched lies in, if any.
    # The lift's height when the hand gripped a door's lever, the lever at rest: how far the lift is below it tells how
    # far the held lever has turned (see door_pull.lever_turn).
    lever_grip_lift: float = 0.0
    gave_up: bool = False  # Whether the robot gave up on an egg; the hunt fails once it has fetched the others.
    targets: dict[str, float] = field(default_factory=lambda: dict(STARTING_TARGETS))
    wheels: tuple[float, float] = (0.0, 0.0)  # Wanted left and right wheel speeds; reset to standing still every tick.
    sent_wheels: tuple[float, float] = (0.0, 0.0)  # The wheel speeds last sent to the robot.

    def next_commands(self) -> dict[str, float]:
        """Return this tick's target for each actuator, by name, with the wheel speeds ramped toward the wanted ones."""

        self.sent_wheels = ramp_wheels(self.sent_wheels, self.wheels)
        left, right = self.sent_wheels

        return {**self.targets, "left_wheel_vel": left, "right_wheel_vel": right}
