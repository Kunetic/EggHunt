"""Writes JSON files safely, for the layout and task files.

A file is written under a temporary name first and then swapped in,
so a program watching the file (like MuJoCo Studio) never reads it half-written.
"""

import json
from pathlib import Path


def save_json(data: dict, path: Path) -> None:
    """Write data to a JSON file, replacing the old file in one go."""

    temporary_path = path.with_name(f".{path.name}.tmp")
    temporary_path.write_text(json.dumps(data, indent=2) + "\n")
    temporary_path.replace(path)
