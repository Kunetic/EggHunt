"""Prefabs: ready-made things to put in a scene, like a table, a cabinet or a mug.

A prefab is either an MJCF file (a model, often made from 3D meshes) or a small JSON file
that names a Python builder and its settings (a procedural prefab, like a cabinet whose
size and number of drawers can change). Both give a MuJoCo model specification (MjSpec)
with one top body, which is placed into a scene under its own name.

Every prefab follows two rules, so things can be placed without knowing them:
- its origin is where it stands: on the floor, or on a surface it's put on;
- its front faces its own -y side, so the back of a cabinet goes against a wall.
"""
