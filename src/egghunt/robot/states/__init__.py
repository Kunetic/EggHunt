"""The building blocks of the robot's behaviors: one state per file.

Each state does one thing, like driving to a spot or closing the gripper,
and reports an outcome when it's finished. Where a state needs a target,
it takes a function that works the target out from the memory and the world state.
"""
