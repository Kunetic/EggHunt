"""Moves the lift so the grasp point ends up at a height, at a steady, gentle speed.

The lift's motor would rush to a new target at 1 to 1.5 m/s. Instead the target
slides toward the goal at LIFT_SPEED (or a speed of its own), and the state then waits for the lift to settle.
A goal past the lift's top or bottom becomes the top or bottom.
"""

from egghunt.robot.hunt_memory import HuntMemory
from egghunt.robot.states.stand_still import StillWatcher
from egghunt.robot.states.targets import NumberFn, glide
from egghunt.robot.stretch_geometry import GRASP_ABOVE_LIFT, LIFT_MAX, LIFT_SPEED
from egghunt.world.world_state import WorldState


class MoveLift:
    """Works out the lift's goal once, when the state starts, slides the target there and waits for the lift."""

    def __init__(
        self, height: NumberFn, above_lift: float | None = GRASP_ABOVE_LIFT, speed: float = LIFT_SPEED
    ) -> None:
        """height gives the grasp point's height in meters above the floor; above_lift is how far the grasp point
        lies above the lift's target in the wrist's pose: GRASP_ABOVE_LIFT with the wrist straight. With None,
        it's measured when the state starts, from where the grasp point is, which suits any pose of the wrist.
        speed is in meters per second."""

        self.height = height
        self.above_lift = above_lift
        self.speed = speed
        self.goal = 0.0
        self.last_time = 0.0
        self.watcher = StillWatcher()

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        """Work out the lift's goal."""

        above_lift = self.above_lift
        if above_lift is None:
            above_lift = world.robot.grasp_point[2] - memory.targets["lift"]
        # A goal past the lift's ends couldn't be reached; the lift goes as far as it can instead.
        self.goal = min(max(self.height(memory, world) - above_lift, 0.0), LIFT_MAX)
        self.last_time = world.time
        self.watcher = StillWatcher()

    def update(self, memory: HuntMemory, world: WorldState) -> str | None:
        """Slide the target toward the goal; report "done" once the lift has reached the goal and stopped."""

        step = self.speed * (world.time - self.last_time)
        self.last_time = world.time
        memory.targets["lift"] = glide(memory.targets["lift"], self.goal, step)

        return "done" if self.watcher.has_arrived(world.robot.lift, self.goal) else None
