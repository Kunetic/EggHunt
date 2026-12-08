"""Tests for the task runner: it runs a copy of the task, reports how the run went, and stops runs."""

import sys
import time
from pathlib import Path

from scene_toolkit.editor.task_runner import TaskRunner
from scene_toolkit.environment.environment_folder import environment_file, load_task_in_environment, task_file
from scene_toolkit.task.task_file import load_task

DATA = Path(__file__).parent / "data" / "test_room"
WAIT_SECONDS = 10.0


def python_command(code: str):
    """Return a run command that runs a bit of Python, with the task file as its argument."""

    return lambda path: [sys.executable, "-u", "-c", code, str(path)]


def wait_until_done(runner: TaskRunner) -> None:
    """Wait for the run to end by itself."""

    deadline = time.monotonic() + WAIT_SECONDS
    while runner.running and time.monotonic() < deadline:
        time.sleep(0.05)


def test_run_writes_the_environment_and_task_and_reports_the_last_line(tmp_path: Path) -> None:
    layout, task = load_task_in_environment(task_file(DATA, "test_task"))
    code = "import sys, pathlib; print('starting'); print('read', pathlib.Path(sys.argv[1]).name)"
    runner = TaskRunner(python_command(code), tmp_path / "run")

    runner.run(layout, task, "hunt")
    wait_until_done(runner)
    status = runner.status()

    assert environment_file(tmp_path / "run").is_file()
    assert load_task(task_file(tmp_path / "run", "hunt")) == task
    assert not status.running
    assert not status.failed
    assert status.message == "read hunt.json"


def test_a_run_that_ends_with_an_error_failed(tmp_path: Path) -> None:
    layout, task = load_task_in_environment(task_file(DATA, "test_task"))
    runner = TaskRunner(python_command("raise SystemExit('no basket')"), tmp_path / "run")

    runner.run(layout, task, "hunt")
    wait_until_done(runner)
    status = runner.status()

    assert status.failed
    assert status.message == "no basket"


def test_stopping_a_run_ends_it_without_failing(tmp_path: Path) -> None:
    layout, task = load_task_in_environment(task_file(DATA, "test_task"))
    runner = TaskRunner(python_command("import time; print('going'); time.sleep(60)"), tmp_path / "run")

    runner.run(layout, task, "hunt")
    assert runner.status().running

    runner.stop()
    status = runner.status()

    assert not status.running
    assert not status.failed


def test_a_new_run_stops_the_one_before(tmp_path: Path) -> None:
    layout, task = load_task_in_environment(task_file(DATA, "test_task"))
    runner = TaskRunner(python_command("import time; time.sleep(60)"), tmp_path / "run")

    runner.run(layout, task, "hunt")
    first = runner.process
    runner.run(layout, task, "hunt")

    assert first.poll() is not None
    assert runner.running
    runner.stop()


def test_without_a_run_there_is_nothing_to_report(tmp_path: Path) -> None:
    runner = TaskRunner(python_command("pass"), tmp_path / "run")

    assert runner.status().message == ""
    assert not runner.status().running
    runner.stop()
