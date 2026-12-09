"""Generates a batch of random apartment layouts, and a web page showing them all from above.

Usage: uv run python scripts/generate_layouts.py [--count 12] [--seed 0] [--settings file] [--out folder]

Each apartment is written as an environment folder, data/generated/layouts/seed_<n>/environment.json,
which the layout editor and the 3D viewer open like any other environment. The page,
data/generated/layouts/index.html, shows every apartment's rooms, walls, doors and windows.
Every door is checked to open for the Stretch from both sides.
"""

import argparse
from pathlib import Path

from egghunt.robot.door_access import robot_door_check
from scene_toolkit.environment.environment_folder import environment_file
from scene_toolkit.generation.apartment_generator import generate_apartment
from scene_toolkit.generation.apartment_settings import load_settings
from scene_toolkit.generation.plan_drawing import review_page
from scene_toolkit.layout.layout_file import save_layout

PROJECT = Path(__file__).resolve().parent.parent
DEFAULT_SETTINGS = PROJECT / "data" / "generator_settings" / "apartment.json"
DEFAULT_OUT = PROJECT / "data" / "generated" / "layouts"


def main() -> None:
    """Generate the apartments, save each one, and write the review page."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--count", type=int, default=12, help="How many apartments to generate.")
    parser.add_argument("--seed", type=int, default=0, help="The first seed; the others follow it.")
    parser.add_argument("--settings", type=Path, default=DEFAULT_SETTINGS, help="The generator settings file.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Where to write the apartments and the page.")
    args = parser.parse_args()
    settings = load_settings(args.settings)

    apartments, folders = [], []
    for seed in range(args.seed, args.seed + args.count):
        apartment = generate_apartment(settings, seed, robot_door_check)
        folder = args.out / f"seed_{seed}"
        folder.mkdir(parents=True, exist_ok=True)
        save_layout(apartment.layout, environment_file(folder))
        apartments.append(apartment)
        folders.append(str(folder.relative_to(PROJECT) if folder.is_relative_to(PROJECT) else folder))

    page = args.out / "index.html"
    page.write_text(review_page(apartments, folders))
    print(f"Wrote {len(apartments)} apartments and {page}")
    print("Open one in the editor:    uv run python scripts/run_layout_editor.py <folder>")
    print("Or in the 3D viewer:       uv run python scripts/view_layout.py <folder>")


if __name__ == "__main__":
    main()
