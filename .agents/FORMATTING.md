# CODE BLOCKS
Use the concept of code blocks to cleanly organize the code and make it readable for humans.
A code block is defined by multiple lines of code that are closely related, for example:
- The lines are a sequence of steps in a multi-step calculation
- The lines affect the same data or class
- The lines make up a for or while loop
Ideally code blocks consist of 3 to 10 closely related lines of code, avoid code blocks longer than 10 lines.

# BLANK LINES
- Add an empty line after a function or class definition and its descriptive comment.
- Add an empty line before the final return statement of a function.
- Ensure there is an empty line both before and after each code block.
- Ensure there is a space before and after operators like: =, <, >, | etc.
- Put one empty line before every comment that starts a new group of code lines, 
  except when the comment is the first line inside a block or bracket,
  no trialing spaces.

# NAMING
- Name files for what they do: gripper_controller.py, reward_gait.py, joint_state_monitor.py.
- Function names should use descriptive verbs: calculate_joint_targets(), reset_episode().
- Parameter / variable names should be descriptive, ideally their purpose can be derived from their name.

# GENERAL COMMENT GUIDELINES
- The purpose of comments is to make the code read like easy-to-follow documentation,
  a person should be able to follow the code flow as if reading a story.
- Write in plain, everyday English, as if explaining to a smart colleague from a different field.
- Use short, simple sentences. Prefer several short sentences over one long one.
- Use one sentence per line, do not cut of sentences at unnatural positions.
- Avoid jargon when a plain word works. Keep a technical term when it is the correct word.
- Comments must match the implementation. Never invent functionality or claim things the code does not do.

# FILE DESCRIPTIONS
- Use plain, natural speaking English, as if explaining it to a child.
- Start every file with a module-level description that explains:
    - The main purpose of the module.
    - How it fits into the larger system (if relevant).

# FUNCTION AND CLASS DESCRIPTIONS
- Give every function and class a short clear description in plain, everyday English.
- Function and class descriptions describe what that modules does in the overall flow of the code,
  how the module fits into the big picture
- Leave out edge cases and implementation details.
- Exception: if a value has a unit or a required format that is easy to get wrong,
  add one extra line for it, e.g. "Angles are in radians."

# CODE LINE COMMENTS
- For a complex, hard to read or important lines: add a short comment behind the line.
- Say what the code does or achieves. Never just repeat the code.
  Bad:  # add 1 to counter
  Good: # Count how many frames we have processed.
- Put a one-line comment above each code block saying what the block achieves.

# GOOD EXAMPLES
```python
def calculate_joint_targets(angles, goals, step_size):
    """Work out where each joint should move next."""

    # Move every joint a small step toward its goal.
    targets = []
    for angle, goal in zip(angles, goals):
        step = clamp(goal - angle, -step_size, step_size)
        targets.append(angle + step)

    # Keep the targets inside the robot's safe range.
    targets = clip_to_limits(targets)

    return targets
```

# BAD EXAMPLES
(cryptic and repeats the code)
```python
def calculate_joint_targets(angles, goals, step_size):
    """Computes clamped delta application over joint vector."""
    # iterate over zip
    targets = []
    for angle, goal in zip(angles, goals):
        # apply clamp
        step = clamp(goal - angle, -step_size, step_size)
        targets.append(angle + step)
    # clip
    return clip_to_limits(targets)
```
