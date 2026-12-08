"""Reads procedural prefab files: which builder makes the prefab, and with which settings.

A procedural prefab file is a small JSON file, for example:
    {"builder": "scene_toolkit.prefabs.builders.cabinet:build_cabinet",
     "params": {"size": [0.8, 0.45, 0.9], "drawers": 3}}
The builder is a Python function, named by its module and function name.
Its params are the default settings; a scene can change only these.
Two prefab files can share a builder with different settings, like a cabinet and a dresser.
"""

import importlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import mujoco

Builder = Callable[..., mujoco.MjSpec]


@dataclass(frozen=True)
class ProceduralPrefab:
    """A builder's name and the default settings to call it with."""

    builder: str
    params: dict


def load_procedural_prefab(path: Path) -> ProceduralPrefab:
    """Read a procedural prefab file."""

    data = json.loads(path.read_text())

    return ProceduralPrefab(builder=data["builder"], params=data.get("params", {}))


def find_builder(builder: str) -> Builder:
    """Return the builder function named like "package.module:function"."""

    module_name, _, function_name = builder.partition(":")
    module = importlib.import_module(module_name)

    return getattr(module, function_name)
