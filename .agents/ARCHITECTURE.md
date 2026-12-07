# MAIN ARCHITECTURAL RULES
- Keep it simple, prefer straightforward solutions over complex designs.
- Code should be easy to understand, maintain, extend and reuse.
- Avoid unnecessary complexity, dependencies, and abstractions.
- Maintain clear separate single responsibilities for files, classes and functions.
- Maintain clear dependency direction:
    - Higher-level code coordinates lower-level functionality.
    - Lower-level code does not depend on the higher-level code that coordinates it.
- State ownership: each piece of shared state has one clear owner.

# LAYERS
Code is organized in four layers, from high-level to low-level:
1. Entry: starts the program, connects components, handles shutdown. No logic.
2. Workflow: the main steps of the process and their order. Reads like a recipe; delegates all details.
3. Domain: components that carry out one workflow step for this application.
4. Primitives: generic technical operations (computation, parsing, scene setup, I/O).
   Knows nothing about the application's workflow.

Rules:
- A module imports only from its own layer or lower layers, never higher.
  Same layer imports are allowed but should be rare.
- A function in a higher layer should read as a list of steps.
  A function in a lower layer should do one technical job.
- If unsure which layer a module belongs to: if it would work unchanged in another project, it is primitives.

# MODULAR CODE DESIGN
- Organize code into small, clearly defined components (functions, classes, files):
    - Each component has one clearly defined responsibility and ownership.
    - Components interact with each other through simple, well-defined functions and methods.
    - Components must not directly modify each other's internal state.
    - Components should depend only on the other components they actually need.
    - Higher-level components coordinate lower-level components, not the other way around.
- Design components so they can perform their responsibility without knowing which other components use them.
- Lower-level modules must not import entry point modules.
- Pass only the data a component needs, rather than giving it access to unrelated parts of the application.
- Avoid creating additional components or abstractions without a clear benefit.

# STATE MANAGEMENT
- Every piece of shared state should have one clearly defined owner.
- Avoid storing multiple independently updated copies of the same state.
- Other components should access shared state through the component that owns it.
- Make changes to shared state explicit and predictable.
- Avoid hidden dependencies on global variables

# FUNCTIONS
- Each function performs one clearly defined task.
- A function's purpose should be explainable in one short sentence.
- Aim for 5–10 lines per function, avoid more than 30 lines (excluding doc-strings, comments, blank lines).
    - If a function becomes too long, look for distinct tasks that can become separate functions.
    - Do not split a function into smaller functions just to satisfy a line limit.
    - Readability and clarity are more important than the exact number of lines.
- Prefer functions that receive the data they need and return results without changing unrelated state.
- Avoid functions that are merely a "pass-through" and contain only 1 line.

# CLASSES
- Each class has one clearly defined purpose.
- Use classes to group related functionality behind a clear interface,
  especially when that functionality needs to share and manage state.
- A class should contain only the data and functionality needed for that responsibility.
- Avoid large classes that manage several unrelated responsibilities.
- Prefer combining smaller, specialized objects over building complex inheritance hierarchies.
- Provide classes with the dependencies and configuration they need.
- Avoid letting classes access unrelated global state.

# CODE FILES / MODULES
- Each Python file is a module with one clearly defined purpose.
- Group functions and classes that work together toward that purpose.
- Keep unrelated functionality in separate modules.
- Aim for 100–200 lines per module, with a maximum of 400 lines.
    - If a module becomes too large, split it by responsibility.
    - Do not split modules arbitrarily just to satisfy a line limit.
    - Use descriptive module names such as gripper_controller.py, reward_gait.py, or joint_state_monitor.py.
- Avoid generic modules such as helpers.py, common.py, or misc.py that collect unrelated functionality.
- Group related modules into subfolders/packages when this makes the project easier to navigate.
- Avoid unnecessary folders and packages that contain only trivial functionality.
- Avoid circular imports.
- Keep entry-point scripts small, they should:
    - Initialize the application.
    - Connect components.
    - Start execution.
    - Handle shutdown.

# CONFIGURATION / SETTINGS
- Keep configuration settings separate from functional code
- Keep configuration settings in separate files where applicable

# TESTS
- Keep regression & unit tests in separate files as much as possible
