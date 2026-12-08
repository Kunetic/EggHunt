"""Runs the task being edited as a separate program, like a simulation in its own viewer window.

The project says which program: a function that turns a task file into a command line.
The runner writes the environment and the task as they are in the editor, saved or not, to a run folder,
then starts the program on that copy, so later edits don't change a run that's going.
One run goes at a time: starting another stops the one before.
The program's output goes to a log in the run folder; its last line is shown as the run's message,
so a program that prints how the run went tells the editor.
"""

import contextlib
import shutil
import signal
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from scene_toolkit.environment.environment_folder import environment_file, task_file
from scene_toolkit.layout.layout_file import Layout, save_layout
from scene_toolkit.task.task_file import Task, save_task

# Turns a task file into the command line that runs it, like ["python", "run_task.py", "<task file>"].
RunCommand = Callable[[Path], list[str]]

LOG_FILE = "run.log"
STOP_SECONDS = 5.0  # How long a run gets to close its window when asked, before it's killed.


@dataclass(frozen=True)
class RunStatus:
    """How the latest run is doing: whether it's still going, whether it ended with an error,
    and the last line it printed.
    """

    running: bool
    failed: bool
    message: str


class TaskRunner:
    """Starts and stops runs of a task, one at a time."""

    def __init__(self, command: RunCommand, folder: Path) -> None:
        self.command = command
        self.folder = folder
        self.process: subprocess.Popen | None = None
        self.stopped = False  # Whether the latest run was stopped from the editor, rather than ending by itself.

    def run(self, layout: Layout, task: Task, name: str) -> None:
        """Stop any run that's going, write the environment and the task to the run folder, and run the task."""

        self.stop()
        shutil.rmtree(self.folder, ignore_errors=True)
        path = task_file(self.folder, name)
        path.parent.mkdir(parents=True)
        save_layout(layout, environment_file(self.folder))
        save_task(task, path)

        with (self.folder / LOG_FILE).open("w") as log:
            self.process = subprocess.Popen(self.command(path), stdout=log, stderr=subprocess.STDOUT)
        self.stopped = False

    def stop(self) -> None:
        """Ask the running program to stop, as Ctrl+C would, so it can close its window; kill it if it doesn't."""

        if not self.running:
            return

        self.stopped = True
        self.process.send_signal(signal.SIGINT)
        try:
            self.process.wait(STOP_SECONDS)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    @property
    def running(self) -> bool:
        """Whether a run is going."""

        return self.process is not None and self.process.poll() is None

    def status(self) -> RunStatus:
        """Tell how the latest run is doing. A run stopped from the editor didn't fail."""

        if self.process is None:
            return RunStatus(running=False, failed=False, message="")

        running = self.running
        failed = not running and not self.stopped and self.process.returncode != 0

        return RunStatus(running, failed, self.last_line())

    def last_line(self) -> str:
        """Return the last line the run printed, or an empty string."""

        with contextlib.suppress(OSError):
            lines = (self.folder / LOG_FILE).read_text().strip().splitlines()
            return lines[-1] if lines else ""

        return ""
