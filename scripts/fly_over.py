"""Flies a camera over apartments in MuJoCo Studio, for recording a video of them.

Usage: uv run python scripts/fly_over.py data/generated/layouts/seed_8/environment.json [more files ...]
       [--duration S] [--delay S] [--loop] [--gfx MODE] [--panels]

Open the address it prints in a browser, press F11 for a full screen, and start recording.
The ceiling is hidden, and Studio's panels too (--panels keeps them). A task file works as well as an environment:
it shows the robot standing in the apartment.

Every apartment gets the same shot, framed by its size: the camera looks at the middle of the apartment from
55 degrees above, circles 70 degrees round it while moving closer, and eases in and out.
It starts --delay seconds after the browser connects, so there's time to start recording.
With several files, the next apartment follows when the shot ends (the page reloads, so the recording has a cut),
for example all the generated ones: data/generated/layouts/seed_*/environment.json. The list starts over after
the last apartment with --loop; without it the last one stays. With one file, --loop starts the shot over.
More apartments come from: uv run python scripts/generate_layouts.py --count 30 --seed 100
Keep your hands off the mouse while it moves, or the browser fights the camera.

Studio shows the scene in a browser by default, because its own window crashes in MuJoCo 4.1.0
("Target not found"). Use --gfx opengl_software for a window drawn without the graphics card.
"""

import argparse
from pathlib import Path

from mujoco.studio import app as studio_app
from mujoco.studio import launch_passive, viewer_protocol

from egghunt.task.egghunt_studio import egghunt_scene_plugin
from scene_toolkit.editor.recording import CameraPath, CameraPathPlugin, ScenePlaylist, clean_config

# The shot: degrees round the scene, degrees above it, distance in multiples of the scene's extent,
# and the height in meters above the floor that the camera looks at.
AZIMUTH = (200.0, 270.0)
ELEVATION = (-55.0, -55.0)
DISTANCE = (1.1, 1.0)
LOOK_HEIGHT = 0.8
DEFAULT_DURATION = 25.0  # Seconds.
DEFAULT_DELAY = 5.0  # Seconds before the first shot.
HOLD = 1.5  # Seconds the camera stays still after a shot, before the next apartment.
LATER_DELAY = 1.0  # Seconds before a shot in a next apartment, while its page loads.


def main() -> None:
    """Start Studio with the apartments, and a camera that flies over each one."""

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "files", type=Path, nargs="+", help="Task files, environment folders or environment.json files."
    )
    parser.add_argument("--duration", type=float, default=DEFAULT_DURATION, help="Seconds each flight takes.")
    parser.add_argument("--delay", type=float, default=DEFAULT_DELAY, help="Seconds to wait before the first flight.")
    parser.add_argument("--loop", action="store_true", help="Start over when the last flight ends.")
    parser.add_argument("--panels", action="store_true", help="Keep Studio's panels on screen.")
    parser.add_argument("--gfx", default="web", choices=viewer_protocol.GFX_MODES, help="Studio graphics mode.")
    args = parser.parse_args()

    # The browser viewer only accepts connections from this computer.
    config = viewer_protocol.ViewerConfig(title=f"EggHunt: {args.files[0].name}", gfx=args.gfx, private=True)
    app = studio_app.App(studio_app.Config() if args.panels else clean_config())
    path = CameraPath(AZIMUTH, ELEVATION, DISTANCE, args.duration, LOOK_HEIGHT)
    paths = [file.resolve() for file in args.files]
    scenes = egghunt_scene_plugin(paths[0])
    several = len(paths) > 1
    camera = CameraPathPlugin(app, path, args.delay, args.loop and not several, several, HOLD, LATER_DELAY)
    plugins = [app, *studio_app.SIM_PLUGINS, scenes, camera]
    if several:
        plugins.append(ScenePlaylist(scenes, paths, args.loop))
    launch_passive.run(config, plugins=plugins)


if __name__ == "__main__":
    main()
