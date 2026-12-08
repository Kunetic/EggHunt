"""Checks that the egg being fetched lies in the robot's basket, on the back of its base."""

from egghunt.prefabs.robot_basket import is_inside_robot_basket
from egghunt.robot.hunt_memory import HuntMemory
from egghunt.world.world_state import WorldState


class CheckRobotBasket:
    """Tells whether the memory's egg is in the robot's basket."""

    def enter(self, memory: HuntMemory, world: WorldState) -> None:
        pass

    def update(self, memory: HuntMemory, world: WorldState) -> str:
        """Report "in_basket" when the egg lies in the basket, or "missed" when it doesn't."""

        robot = world.robot
        egg = world.find(memory.egg_id).position

        return "in_basket" if is_inside_robot_basket(egg, robot.basket_floor, robot.yaw) else "missed"
