"""Helps record videos of a scene in MuJoCo Studio: a camera that glides along the same path in every scene,
a playlist of scenes that follow each other, and a screen without Studio's panels.

A camera path is described relative to the scene's size, so it frames a small and a big apartment alike:
the camera always looks at the middle of the scene, at a set height, from a distance that's a multiple of the
scene's extent. Its azimuth, elevation and distance each ease from a start value to an end value, slowly at both ends.
The ceiling is hidden while the camera moves, so it looks down into the rooms.
With a playlist, the next scene is shown when the camera has finished its path and held still for a moment;
the path then starts over on the new scene. Studio reloads its browser page for each new scene.
"""

import time
from dataclasses import dataclass
from pathlib import Path

import mujoco
from mujoco.studio import app as studio_app
from mujoco.studio import messages, plugin, ux

from scene_toolkit.editor.layout_studio_plugin import LayoutScenePlugin
from scene_toolkit.scene.scene_builder import CEILING_GROUP


@dataclass(frozen=True)
class CameraPath:
    """Where the camera goes: each of its settings runs from a start to an end value over a duration.

    Azimuth and elevation are in degrees, distance is in multiples of the scene's extent, duration in seconds.
    The camera looks at the middle of the scene, look_height meters above the floor.
    """

    azimuth: tuple[float, float]
    elevation: tuple[float, float]
    distance: tuple[float, float]
    duration: float
    look_height: float = 0.0


@dataclass(frozen=True)
class CameraPose:
    """The camera's settings at one moment."""

    azimuth: float
    elevation: float
    distance: float


def camera_pose(path: CameraPath, seconds: float, loop: bool = False) -> CameraPose:
    """Return the camera's pose a number of seconds after the path started.

    Before the start it holds the first pose. After the end it holds the last one, or with loop it starts over.
    """

    seconds = max(seconds, 0.0)
    progress = (seconds % path.duration) / path.duration if loop else min(seconds / path.duration, 1.0)
    eased = progress * progress * (3.0 - 2.0 * progress)  # Smoothstep: slow at both ends.

    def between(values: tuple[float, float]) -> float:
        return values[0] + (values[1] - values[0]) * eased

    return CameraPose(between(path.azimuth), between(path.elevation), between(path.distance))


def clean_config() -> studio_app.Config:
    """Return a Studio app configuration that shows the scene without panels, toolbar, gizmo or status bar."""

    return studio_app.Config(
        show_info=False,
        show_profiler=False,
        show_console=False,
        show_options=False,
        show_toolbar=False,
        show_view_gizmo=False,
        show_status_bar=False,
        show_inspector=False,
    )


@dataclass(frozen=True)
class NextSceneEvent(messages.Event):
    """Asks the scene playlist to show its next scene."""


def next_index(index: int, count: int, loop: bool) -> int:
    """Return the position after one in a playlist: the next one, then the first again when looping, else the last."""

    return (index + 1) % count if loop else min(index + 1, count - 1)


class ScenePlaylist(plugin.SimPlugin):
    """Shows a list of environments or tasks one after the other, each time a NextSceneEvent arrives."""

    def __init__(self, scenes: LayoutScenePlugin, paths: list[Path], loop: bool = False) -> None:
        """Step through paths in order, starting from the first, which the scenes plugin shows already.

        With loop, the list starts over after the last one; without it, the last one stays.
        """

        self.scenes = scenes
        self.paths = paths
        self.loop = loop
        self.index = 0

    @messages.handler
    def next_scene(self, _: NextSceneEvent) -> None:
        following = next_index(self.index, len(self.paths), self.loop)
        if following != self.index:
            self.index = following
            self.scenes.show(self.paths[following])


class CameraPathPlugin(plugin.ViewerPlugin):
    """Moves Studio's camera along a path, starting a while after a browser has connected and the scene is shown.

    Each scene that arrives (a first one, or one rebuilt after a file change or by a playlist) starts the path again,
    after the delay for the first scene, or after later_delay for the others, which gives the browser page
    time to reload. The camera is only touched while it moves, so after the path ends the user can take over.
    With advance, a NextSceneEvent is sent once the path has ended and the camera has held still for hold seconds;
    without it, loop starts the path over in the same scene.
    """

    def __init__(
        self,
        app: studio_app.App,
        path: CameraPath,
        delay: float = 0.0,
        loop: bool = False,
        advance: bool = False,
        hold: float = 0.0,
        later_delay: float = 0.0,
    ) -> None:
        """Move the app's camera along a path, once or in a loop, and ask for the next scene when advance is set."""

        self.app = app
        self.path = path
        self.delay = delay
        self.loop = loop
        self.advance = advance
        self.hold = hold
        self.later_delay = later_delay
        self.model: mujoco.MjModel | None = None
        self.start = 0.0
        self.last: CameraPose | None = None
        self.asked = False

    @messages.handler
    def move(self, _: messages.UpdateEvent) -> None:
        model = getattr(self.viewer, "model", None)
        if model is None:
            return

        now = time.monotonic()
        if model is not self.model:
            self.start = now + (self.later_delay if self.model is not None else self.delay)
            self.model = model
            self.last = None
            self.asked = False
            self.app.ux_state.camera_index = ux.TUMBLE_CAMERA_IDX
            self.viewer.vis_options.geomgroup[CEILING_GROUP] = 0

        if self.advance and not self.asked and now - self.start >= self.path.duration + self.hold:
            self.asked = True
            self.viewer.send_to_sim(NextSceneEvent())

        pose = camera_pose(self.path, now - self.start, self.loop)
        if pose == self.last:
            return

        self.last = pose
        camera = self.viewer.camera
        camera.type = mujoco.mjtCamera.mjCAMERA_FREE
        camera.trackbodyid = -1
        camera.fixedcamid = -1
        camera.lookat[:] = [model.stat.center[0], model.stat.center[1], self.path.look_height]
        camera.distance = pose.distance * model.stat.extent
        camera.azimuth = pose.azimuth
        camera.elevation = pose.elevation
