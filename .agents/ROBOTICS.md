- The main robot controller should be a state-machine that reads like a workflow,
  the actual motor commands are inside the states.
- The world data the robot controller uses lives in a separate world-state module,
  the information in this world-state module can be supplied the by the simulator,
  or it can be supplied by sensors in the world.
- When testing robot behaviors in simulation let the human watch along to evaluate,
  only have 1 simulation open to watch at once, confirm the human saw it before starting a new one.
- Developing multi-stage robot behaviors one stage at a time, for example:
  the different stages of opening a door that turns towards the robot:
    - Stage 1: position in front of the door, grasp the handle, pull the handle down
    - Stage 2: holding the handle down, pull the door backwards until it is about 15 degrees open
    - Stage 3: move the handle back up, release it gently
    - Stage 4: rotate and move the robot so that the arm can extend and the gripper can hook behind the door
    - Stage 5: hook the gripper around the door and pull the door open
    - Stage 6: when the door is about 45 degrees open, change from pulling to pushing it open further