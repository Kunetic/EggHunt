"""Where EggHunt keeps its data, worked out from where this file lives in the project."""

from pathlib import Path

PROJECT_FOLDER = Path(__file__).resolve().parents[2]
PREFAB_FOLDER = PROJECT_FOLDER / "data" / "prefabs"
