"""Moves some actuator targets together, like folding the wrist in or closing the gripper.

The targets glide from where they were to the pose over the given time, instead of jumping,
so a held egg isn't flung away by a fast swing. The state then waits a moment for the joints to settle.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState

SETTLE_SECONDS = 0.5


class SetPose:
    """Glides to a partial pose, then waits for the joints to settle."""

    def __init__(self, pose: dict[str, float], seconds: float) -> None:
        self.pose = pose
        self.seconds = seconds
        self.started = 0.0
        self.start_pose: dict[str, float] = {}

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Remember where the targets start from."""

        self.started = world.time
        self.start_pose = {name: memory.targets[name] for name in self.pose}

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Move the targets along, and report "done" once the glide and the settling time are over."""

        elapsed = world.time - self.started
        share = min(elapsed / self.seconds, 1.0)
        for name, goal in self.pose.items():
            memory.targets[name] = self.start_pose[name] + (goal - self.start_pose[name]) * share

        return "done" if elapsed >= self.seconds + SETTLE_SECONDS else None
