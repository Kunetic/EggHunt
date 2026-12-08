// Runs the shown task from the task menu, like a simulation of it in its own window.
// The server starts the run on the task as it is in the editor, saved or not, and stops any run before it.
// While a run is going, the toolbar's status line shows the last thing it printed;
// when it ends with an error, that line turns red.

import { fetchRun } from "./api.js";
import { runAction, showStatus, state } from "./editor_state.js";

const POLL_MS = 1000; // How often a run's progress is checked.

let polling = null;

// Run the shown task, stopping any run that's going.
export async function runTask() {
  if ((await runAction("run_task")) !== null) {
    showStatus(`Running ${state.layers.task}…`);
    followRun();
  }
}

// Stop the run that's going.
export async function stopRun() {
  clearInterval(polling);
  await runAction("stop_task");
  showStatus("Run stopped");
}

// Check on the run every so often, showing its last line, until it ends.
function followRun() {
  clearInterval(polling);
  polling = setInterval(async () => {
    const run = await fetchRun();
    state.run = run;
    if (run.message) {
      showStatus(run.message, run.failed);
    }
    if (!run.running) {
      clearInterval(polling);
    }
  }, POLL_MS);
}
