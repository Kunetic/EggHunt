"""Where EggHunt keeps its data, worked out from where this file lives in the project."""

from pathlib import Path

PROJECT_FOLDER = Path(__file__).resolve().parents[2]
DATA_FOLDER = PROJECT_FOLDER / "data"
ENVIRONMENT_FOLDER = DATA_FOLDER / "environments"
PREFAB_FOLDER = PROJECT_FOLDER / "assets" / "prefabs"
MATERIAL_FOLDER = PROJECT_FOLDER / "assets" / "materials"
VISUAL_SETTINGS_FILE = DATA_FOLDER / "generator_settings" / "visual_settings.json"
