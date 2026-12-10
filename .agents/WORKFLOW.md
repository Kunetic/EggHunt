# GENERAL
- Be very precise and thorough, make no mistakes.
- Never commit API keys.
- Ask before adding any external dependency.
- Preserve existing public interfaces, unless changes are approved.
- Keep existing tests intact unless they are outdated or incorrect, and fix the code to make them pass.
- Treat ignored files as off-limits by default.
- Read task-relevant VS Code configurations and training logs when necessary,
  but do not modify them without authorization.

# PLANNING WORKFLOW
- Begin every task by planning first.
- Keep planning, investigation, and validation proportional to the task.
- Remain in planning until I explicitly approve implementation, for example using “implement” or "make it so".
- You may inspect files and run read-only checks while planning.
- Do not edit files or run commands that change state while planning.
- indicate which files, functions or classes you intend to add and why
- After implementing a plan, return to planning mode.

# EFFICIENCY
- First look for appropriate already existing functionality, reusable code, libraries or modules.
- Avoid unrelated file exploration, unnecessary tool calls, and extensive reports.
- Do not add functionality that wasn't requested.
- Look for the most minimal implementation possible.
- Use existing functions and modules before creating new implementations.
- Use existing error handling and utilities.
- Look for opportunities to reuse code in functions and if needed separate modules
- Avoid overengineering, focus on the core functionality that is requested.
- Keep the implementation simple and avoid unnecessary configuration frameworks or abstractions.

# PSEUDO CODE WORKFLOW
When using pseudo code as a basis / technical design during planning:
- analyse the technical design, point out problems, faulty logic, missing functionality
- propose possible improvements and ask questions where needed
- preserve function, class, variable and other naming as much as possible
- preserve comments as much as possible
- convert the tech-design comments into comprehensible comments

# Commits and branches
- Keep commits focused and atomic.
- Use an imperative, capitalized commit subject with no trailing period.
- Inspect staged changes before committing.
- Do not add AI co-author or attribution lines.
- Prefer follow-up commits over amending commits while addressing review feedback.