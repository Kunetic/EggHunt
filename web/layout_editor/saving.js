// Saving layers. Each layer has its own file: the environment's environment.json, and a file per task.
// Saving one layer can need another saved along: a task whose egg rests on a new table needs the environment
// with that table, and an environment that lost a table needs the tasks that used it saved too.
// The server tells which ones; this module asks before saving them along.

import { runAction, state } from "./editor_state.js";

// Save the environment and/or some tasks, asking first when others must be saved along.
// Returns null when saved (or the question was declined), or the reason it was refused.
export async function saveLayers(environment, tasks) {
  const params = { environment, tasks };
  const result = await runAction("save", params);
  if (result === null) {
    return state.lastError;
  }
  if (!result.also) {
    return null;
  }
  if (!window.confirm(alsoQuestion(environment, tasks, result.also))) {
    return null;
  }

  return (await runAction("save", { ...params, confirmed: true })) === null ? state.lastError : null;
}

// Save the shown task under a new name, and edit that one. When the task needs the environment saved first,
// ask, save it, and try again. Returns null when it worked, or the reason it was refused.
export async function saveTaskAs(name, newName) {
  const params = { name, new_name: newName };
  const result = await runAction("save_task_as", params);
  if (result === null) {
    return state.lastError;
  }
  if (!result.also) {
    return null;
  }

  const question = `Task ${name} uses things only the unsaved environment has. Save the environment first?`;
  if (!window.confirm(question) || (await saveLayers(true, [])) !== null) {
    return "The environment needs saving first";
  }

  return (await runAction("save_task_as", params)) === null ? state.lastError : null;
}

// The HTML for the dot after a label of a layer with unsaved changes, or nothing.
export function unsavedDot(unsaved) {
  return unsaved ? '<span class="unsaved-dot"></span>' : "";
}

// Whether a layer has unsaved changes; the task layer is named by its task.
export function isUnsaved(task = null) {
  return task === null ? state.file.environment_unsaved : state.file.unsaved_tasks.includes(task);
}

// The question asked before saving other layers along with the ones asked for.
function alsoQuestion(environment, tasks, also) {
  const asked = environment ? "the environment" : `task ${tasks.join(", ")}`;
  const others = [];
  if (also.environment) {
    others.push("the environment");
  }
  if (also.tasks.length) {
    others.push(`task${also.tasks.length > 1 ? "s" : ""} ${also.tasks.join(", ")}`);
  }
  const reason = environment
    ? "their files use things the environment no longer has"
    : "it uses things only the unsaved environment has";

  return `Saving ${asked} also needs ${others.join(" and ")} saved: ${reason}. Save them too?`;
}
