"""Generates a batch of random apartment layouts, and a web page showing them all from above.

Usage: uv run python scripts/generate_layouts.py [--count 12] [--seed 0] [--settings file] [--furniture file]
       [--out folder] [--bare]

Each apartment is written as an environment folder, data/generated/layouts/seed_<n>/environment.json,
which the layout editor and the 3D viewer open like any other environment. The page,
data/generated/layouts/index.html, shows every apartment's rooms, walls, doors and windows.
Every door is checked to open for the Stretch from both sides. Each apartment is furnished, with volumes for
props, keeping the furniture out of the robot's way (--bare leaves the furniture out). Each also gets a task,
tasks/start.json, with only where the robot starts: just inside the front door, facing into the apartment.
"""

import argparse
from dataclasses import replace
from pathlib import Path

from egghunt.robot.door_access import robot_door_check
from egghunt.robot.furniture_access import make_furniture_check
from egghunt.robot.robot_start import pick_robot_start
from egghunt.task.task_scene import egghunt_catalog
from scene_toolkit.environment.environment_folder import environment_file, task_file
from scene_toolkit.generation.apartment_generator import generate_apartment
from scene_toolkit.generation.apartment_settings import load_settings
from scene_toolkit.generation.furnishing import furnish_apartment
from scene_toolkit.generation.furniture_rules import load_rules
from scene_toolkit.generation.plan_drawing import review_page
from scene_toolkit.layout.layout_file import save_layout
from scene_toolkit.task.task_file import Task, save_task

PROJECT = Path(__file__).resolve().parent.parent
DEFAULT_SETTINGS = PROJECT / "data" / "generator_settings" / "apartment.json"
DEFAULT_FURNITURE = PROJECT / "data" / "generator_settings" / "furniture.json"
DEFAULT_OUT = PROJECT / "data" / "generated" / "layouts"
START_TASK = "start"  # The task in each apartment that holds only where the robot starts.


def main() -> None:
    """Generate the apartments, save each one, and write the review page."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--count", type=int, default=12, help="How many apartments to generate.")
    parser.add_argument("--seed", type=int, default=0, help="The first seed; the others follow it.")
    parser.add_argument("--settings", type=Path, default=DEFAULT_SETTINGS, help="The generator settings file.")
    parser.add_argument("--furniture", type=Path, default=DEFAULT_FURNITURE, help="The furniture rules file.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Where to write the apartments and the page.")
    parser.add_argument("--bare", action="store_true", help="Leave the furniture out.")
    args = parser.parse_args()
    settings, rules, catalog = load_settings(args.settings), load_rules(args.furniture), egghunt_catalog()
    furniture_check = make_furniture_check(catalog)

    apartments, folders, starts = [], [], []
    for seed in range(args.seed, args.seed + args.count):
        apartment = generate_apartment(settings, seed, robot_door_check)
        if not args.bare:
            apartment = replace(apartment, layout=furnish_apartment(apartment, rules, catalog, furniture_check))
        folder = args.out / f"seed_{seed}"
        folder.mkdir(parents=True, exist_ok=True)
        save_layout(apartment.layout, environment_file(folder))
        start = pick_robot_start(apartment, catalog)
        start_file = task_file(folder, START_TASK)
        start_file.parent.mkdir(exist_ok=True)
        save_task(Task(start, [], seed=apartment.seed), start_file)
        apartments.append(apartment)
        starts.append(start)
        folders.append(str(folder.relative_to(PROJECT) if folder.is_relative_to(PROJECT) else folder))

    page = args.out / "index.html"
    page.write_text(review_page(apartments, folders, catalog, starts))
    print(f"Wrote {len(apartments)} apartments and {page}")
    print("Open one in the editor:    uv run python scripts/run_layout_editor.py <folder>")
    print(f"Or with the robot in 3D:   uv run python scripts/view_layout.py <folder>/tasks/{START_TASK}.json")


if __name__ == "__main__":
    main()
