- The main robot controller should be a state-machine that reads like a workflow,
  the actual motor commands are inside the states.
- The world data the robot controller uses lives in a separate world-state module,
  the information in this world-state module can be supplied the by the simulator,
  or it can be supplied by sensors in the world.
- When testing robot behaviors in simulation let the human watch along to evaluate.